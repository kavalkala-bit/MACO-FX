import {C,validFilter,calculate} from '../docs/engine.mjs';

const positive = x => Number.isFinite(Number(x)) && Number(x) > 0;
export function parseWatchCommand(text, geography) {
  const [verb, ...args] = text.trim().split(/\s+/).slice(1);
  if (verb === 'list' && args.length === 0) return { action: 'list' };
  if (verb === 'remove' && args.length === 1) return { action: 'remove', id: args[0] };
  if (['pause','resume'].includes(verb) && args.length === 1) return { action: verb, id: args[0] };
  if (verb === 'target' && args.length === 2) {
    const target = args[1].toLowerCase() === 'off' ? null : Number(args[1]);
    if (target !== null && !positive(target)) return { error: 'Целевой курс должен быть положительным числом или off.' };
    return { action: 'target', id: args[0], target_rate: target };
  }
  if (verb !== 'add' || args.length < 5 || args.length > 6) return { error: 'Формат: /watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash [целевой_курс]' };
  const [rawAmount, from, to, start, end, rawTarget] = args;
  const amount = Number(rawAmount), target = rawTarget == null ? null : Number(rawTarget);
  if (!positive(amount) || amount > 1e9 || !C.includes(from.toUpperCase()) || !C.includes(to.toUpperCase()) || from.toUpperCase() === to.toUpperCase()
      || !validFilter(start, geography) || !validFilter(end, geography) || (rawTarget != null && !positive(target))) {
    return { error: 'Некорректная сумма, валюта, endpoint или целевой курс. Используйте /watch add 25000 RUB RSD RU:tver:cash RS:novi-sad:cash [целевой_курс]' };
  }
  return { action: 'add', observation: {
    id: crypto.randomUUID(), schema: 'maco-fx.observation.v1', created_at: new Date().toISOString(),
    from_amount: amount, from_currency: from.toUpperCase(), to_currency: to.toUpperCase(), start, end,
    start_city: start.split(':')[1] || '', end_city: end.split(':')[1] || '',
    allow_local_movement: false, allow_intercity_travel: false, allow_border_crossing: false, carry_cash: false,
    local_cost: 0, intercity_cost: 0, border_cost: 0, target_rate: target, active: true, delivery: 'inactive',
    notification_state: { route_signature: null, best_rate: null, conditions_signature: null }
  }};
}

export function observeWatch(observation, rows, conditionsSignature = '') {
  const state = observation.notification_state || { route_signature: null, best_rate: null, conditions_signature: null };
  const best = rows?.[0];
  const events = [];
  if (best) {
    const signature = JSON.stringify({ name: best.name, path: (best.path || []).map(x => x.description || x.id || x.name) });
    const rate = best.z / observation.from_amount;
    const hadRoute = state.route_present ?? Boolean(state.route_signature);
    if (!hadRoute) events.push({ type: 'route_available', signature, rate, row: best });
    else if (signature !== state.route_signature) events.push({ type: 'route_changed', signature, rate, row: best });
    if (hadRoute && state.best_rate != null && rate > state.best_rate * 1.000001 && (!observation.target_rate || rate >= observation.target_rate)) {
      events.push({ type: 'rate_improved', signature, rate, row: best });
    }
    state.route_signature = signature;
    state.best_rate = rate;
    state.route_present = true;
  } else {
    state.route_signature = null;
    state.best_rate = null;
    state.route_present = false;
  }
  if (state.conditions_signature && conditionsSignature && state.conditions_signature !== conditionsSignature) {
    events.push({ type: 'conditions_changed', signature: conditionsSignature });
  }
  if (conditionsSignature) state.conditions_signature = conditionsSignature;
  observation.notification_state = state;
  // A deterministic event key gives the caller an idempotency key in KV.
  return events.map(e => ({ ...e, event_key: `${observation.id}:${e.type}:${e.signature || ''}:${e.rate ?? ''}` }));
}

export function evaluateWatch(observation, snapshot, geography, commercial, now = Date.now()) {
  const { rows } = calculate(snapshot, {
    f: observation.from_currency, t: observation.to_currency, amount: observation.from_amount,
    start: observation.start, end: observation.end, now, geography,
    allowLocalMovement: observation.allow_local_movement,
    allowIntercityTravel: observation.allow_intercity_travel,
    allowBorderCrossing: observation.allow_border_crossing, carryCash: observation.carry_cash,
    localCost: observation.local_cost, intercityCost: observation.intercity_cost, borderCost: observation.border_cost
  });
  const conditions = (commercial?.conditions_history || []).slice(-1)[0];
  const signature = conditions ? JSON.stringify({ provider_id: conditions.provider_id, changed_at: conditions.changed_at, summary: conditions.summary }) : '';
  return observeWatch(observation, rows, signature);
}

export function formatWatchEvent(observation, event) {
  const rate = Number(event.rate || 0).toLocaleString('ru-RU', { maximumFractionDigits: 6 });
  const label = { route_available: 'Появился маршрут', route_changed: 'Изменился лучший маршрут', rate_improved: 'Улучшился курс', conditions_changed: 'Изменились условия источника' }[event.type] || 'Обновление наблюдения';
  return `${label}: ${observation.from_amount} ${observation.from_currency} → ${observation.to_currency}${event.rate ? `; ${rate} ${observation.to_currency}/${observation.from_currency}` : ''}. Проверьте актуальные условия и комиссии в источнике.`;
}

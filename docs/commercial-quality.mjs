// Quote evidence is independent from institution trust (the provider tier).
export function quoteEvidenceClass(record, source = {}, now = Date.now()) {
  const exact = record?.evidence_kind === 'exact_transaction_quote'
    && record?.confirmed_by
    && record?.conditions_confirmed === true
    && Number.isFinite(Number(record?.input)) && Number(record.input) > 0
    && Number.isFinite(Number(record?.output)) && Number(record.output) > 0
    && Number.isFinite(Date.parse(record?.expires_at))
    && Date.parse(record.expires_at) >= now;
  if (exact) return 'A';
  const direct = source?.source_kind === 'direct_provider'
    && Number.isFinite(Number(record?.buy)) && Number(record.buy) > 0
    && Number.isFinite(Number(record?.sell)) && Number(record.sell) >= Number(record.buy);
  return direct ? 'B' : 'C';
}

export function quoteDateLabel(rateDate) {
  return typeof rateDate === 'string' && rateDate.trim() ? rateDate : 'дата курса не подтверждена';
}

export function quoteAgeHours(fetchedAt, now = Date.now()) {
  const timestamp = Date.parse(fetchedAt || '');
  return Number.isFinite(timestamp) ? Math.max(0, (now - timestamp) / 3600000) : null;
}

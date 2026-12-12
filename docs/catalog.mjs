// Local review queue. A candidate never becomes a priced or trusted source automatically.
export function catalogEntry(input, publishedIds=[], existing=[]){
 const clean=(v,n=500)=>String(v??'').trim().slice(0,n);
 const name=clean(input.name,120),target=clean(input.target,100),type=clean(input.type,20),link=clean(input.url,1000),evidence=clean(input.evidence,1500),direction=clean(input.direction,300),methods=clean(input.methods,300);
 if(!name||!evidence||!['cash','bank','transfer','cash_in'].includes(type))throw Error('Укажите название, категорию и основание для проверки.');
 if(target&&!publishedIds.includes(target))throw Error('Исходный канал отсутствует в текущем снимке.');
 if(link){let u;try{u=new URL(link)}catch{throw Error('Укажите корректную HTTPS-ссылку.')}if(u.protocol!=='https:'||u.username||u.password)throw Error('Только HTTPS без учетных данных.');}
 const id=clean(input.id,100)||'candidate-'+(crypto.randomUUID?.()||Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join(''));
 if(!/^candidate-[a-z0-9-]+$/.test(id)||publishedIds.includes(id))throw Error('Неверный идентификатор кандидата.');
 return {id,name,target,type,url:link,evidence,direction,methods,tier:'C',status:'research'};
}
export function mergeCatalog(queue,entry){return [...queue.filter(x=>x.id!==entry.id),entry]}

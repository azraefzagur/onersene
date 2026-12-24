"""Önersene • yemek ve çalışma planları"""
import re
from decimal import Decimal
import budget_discounts, catalog, hours
from recommend import fold, sanitize_history, distance_km, chat_response
from account_api import ApiError

def amount(t):
    t=fold(t)
    num=r'(\d{1,3}(?:\.\d{3})+|\d{1,7})(?:,(\d{1,2}))?'
    for pattern in [num+r'\s*(?:tl|₺|lira|butce)',r'(?:butce\w*|en fazla|maksimum|₺)\s*:?\s*'+num]:
        m=re.search(pattern,t)
        if m:return int(m[1].replace('.',''))*100+int((m[2] or '').ljust(2,'0'))

def meters(a,b):
    return round(distance_km(a['latitude'],a['longitude'],b['latitude'],b['longitude'])*1000)

def respond(message,history,lat,lng,ai,user_history):
    t=fold(message)
    hist=sanitize_history(history)
    last=hist[-1] if hist else {}
    previous=[r['businessId'] for r in last.get('recommendations',[])]
    pair=bool(re.search('yemek|restoran|lokanta|ogle yem|aksam yem|kahvalti|kebap',t) and re.search('ders|calis|laptop|kahve|kafe',t))
    if not pair and re.search('sonra|ardindan|ustune',t) and re.search('ders|calis|laptop|kahve|kafe',t) and re.search('yemek|restoran|lokanta',fold(last.get('message',''))):
        pair=True
    compare=bool(re.search('kiyasla|karsilastir|hangisi|hangisini| mi .* m[iu]\\b',t))
    follow=last.get('reply','').startswith('[Plan]') and bool(re.search(r'butce|\d+\s*(tl|₺|lira)|daha|degistir|baska|alternatif|ayni|priz|wifi|sessiz|ucuz|yakin|kisi|ilkini|ikincisini|pahali',t))
    if not (pair or follow or compare):return
    if follow and len(previous)==2 and 'ters' in last.get('reply',''):previous.reverse()
    old=last.get('reply','') if follow else ''
    limit=amount(t)
    if limit is None and old:limit=amount(old)
    if limit is None and (follow or pair):
        for h in reversed(hist):
            limit=amount(h['message'])
            if limit is not None:break
    count=re.search(r'\b([1-9]\d?|bir|iki|uc|dort|bes)\s*kisi',t+' '+old)
    n={'bir':1,'iki':2,'uc':3,'dort':4,'bes':5}.get(count[1],count[1]) if count else 1
    n=int(n)
    if 'kisi basi' in t and amount(t) is not None:limit*=n
    gps=lat is not None and lng is not None
    hidden=set((user_history or {}).get('hidden') or [])
    places={b['id']:b for b in catalog.all_businesses() if b['id'] not in hidden}
    named=[i for i,b in places.items() if re.search(r'(?<!\w)'+re.escape(fold(b['name']))+r'(?!\w)',t)]
    if compare and not pair and len(named)<2:
        if named or len(previous)<2:return
        named=[i for i in previous if i in places]
    if compare and len(named)<2:return
    compare=compare and not pair
    info={}
    camps={}
    for i,b in places.items():
        if compare and i not in named[:3]:continue
        if not compare and b['categoryId'] not in (1,2):continue
        if not compare and named and any(places[k]['categoryId']==b['categoryId'] for k in named) and i not in named:continue
        flags=b.get('amenities',[])
        state=hours.open_status(b).get('isOpen')
        if not compare and ('su an acik' in t or 'simdi acik' in t) and state is not True:continue
        menu=[]
        for x in catalog.menu_for(i):
            if x.get('price') is None:continue
            if x.get('isAvailable') is False:continue
            sec=fold(x['section'])
            if b['categoryId']==1 and not re.search('ana|kebap|yemek|izgara|burger|pide|doner|pizza|makarna',sec):continue
            if b['categoryId']==2 and not re.search('kahve|icecek|cay|coffee',sec):continue
            p=int(Decimal(str(x['price']))*100)
            if p>0:menu.append((p,x['name']))
        if not menu and not compare:continue
        menu.sort()
        if menu:
            chosen=next((x for x in menu if fold(x[1]) in t),menu[0])
            price,name=chosen
        else:price,name=None,''
        camps[i]=catalog.active_campaigns(i)
        info[i]=dict(id=i,name=b['name'],product=name,price=price,open=state,
          features=[catalog.AMENITIES[k] for k in flags if k in catalog.AMENITIES and k!='card'],
          distance=meters(dict(latitude=lat,longitude=lng),b) if gps else None,rating=b.get('rating'))
    choices=[]
    pair_meta={}
    def eval_pair(a_id,b_id):
        key=(a_id,b_id)
        if key not in pair_meta:
            used_ids=set()
            sub_a=Decimal(info[a_id]['price']*n)/Decimal('100')
            disc_a=budget_discounts.apply_order_discount(sub_a,camps.get(a_id,[]),applied_ids=used_ids)
            if disc_a['appliedKey'] is not None:used_ids.add(disc_a['appliedKey'])
            sub_b=Decimal(info[b_id]['price']*n)/Decimal('100')
            disc_b=budget_discounts.apply_order_discount(sub_b,camps.get(b_id,[]),applied_ids=used_ids)
            orig_k=(info[a_id]['price']+info[b_id]['price'])*n
            cost_k=int((disc_a['finalTotal']+disc_b['finalTotal'])*100)
            sav_k=int((disc_a['savings']+disc_b['savings'])*100)
            pair_meta[key]=(orig_k,cost_k,sav_k,disc_a,disc_b)
        return pair_meta[key]
    study=bool(re.search('ders|calis|laptop',t) or 'ders' in old)
    needs=[k for w,k in [('priz','outlets'),('wi-?fi','wifi'),('sessiz','quiet')] if re.search(w,t+' '+old)]
    if not compare:
        for a in info:
            if places[a]['categoryId']!=1:continue
            for b in info:
                if places[b]['categoryId']!=2:continue
                flags=places[b]['amenities']
                if study and 'quiet' not in flags:continue
                if any(k not in flags for k in needs):continue
                if follow and len(previous)==2:
                    if 'ayni restoran' in t or 'kafeyi degistir' in t:
                        if a!=previous[0] or b==previous[1]:continue
                    if 'ayni kafe' in t or 'restorani degistir' in t:
                        if b!=previous[1] or a==previous[0]:continue
                    if re.search('baska|alternatif|degistir',t) and [a,b]==previous:continue
                _,cost,_,_,_=eval_pair(a,b)
                walk=meters(places[a],places[b])
                near=(info[a]['distance'] or 0)+walk
                if follow and len(previous)==2 and all(i in info for i in previous):
                    if re.search('daha ucuz|daha ekonomik',t) and cost>=eval_pair(previous[0],previous[1])[1]:continue
                    if 'daha yakin' in t and near>=(info[previous[0]]['distance'] or 0)+meters(*(places[i] for i in previous)):continue
                choices.append((near,cost,a,b,walk))
        choices.sort()
    eligible=[c for c in choices if limit is None or c[1]<=limit]
    if follow and 'daha ucuz' in t:eligible.sort(key=lambda c:c[1])
    short=eligible[:8]
    if eligible:
        for c in [min(eligible,key=lambda x:x[1]),*eligible[8:]]:
            if len(short)>=12:break
            if c not in short:short.append(c)
    ids=named[:3] if compare else sorted({i for c in short for i in c[2:4]})
    used=[info[i] for i in ids if i in info]
    minimum=min((c[1] for c in choices),default=None)
    payload=dict(istek=message,gecmis=[h['message'] for h in hist[-4:]],kisi=n,butceKurus=limit,
                 karsilastir=compare,mekanlar=used,
                 secenekler=[dict(no=j,yemek=a,kafe=b,toplamKurus=cost,orijinalKurus=eval_pair(a,b)[0],indirimKurus=eval_pair(a,b)[2],kusUcusuMetre=w) for j,(_,cost,a,b,w) in enumerate(short)])
    if not short and not compare:
        payload['durum']='Uygun ikili yok. Kısıtı gevşetmeyi sor.'
    schema={'type':'object','properties':{'no':{'type':'integer'},'reply':{'type':'string'}},'required':['no','reply']}
    if not compare and not short:payload['enAzKurus']=minimum
    answer=ai._json("""Türkçe samimi, en fazla iki kısa cümle. Sadece verilen verileri kullan. Fiyatlar kuruş, mesafeler kuş uçuşu. Sayıları kart gösterir, yanıtta sayı verme. Kıyaslamada iki mekânın somut farkını belirt, no=0. Aksi halde istenen sıraya, yakınlığa ve açık olanlara öncelik vererek uygun yemek ve kafe ikilisinin no değerini seç, nedenini anlat. Uymuyorsa no=-1 ve tek bir netleştirme sorusu. Kapalı işletmeyi açık gösterme. Yürüme süresi, indirim ve özellik uydurma.""",payload,schema)
    if not isinstance(answer,dict) or type(answer.get('no'))!=int or not isinstance(answer.get('reply'),str) or not answer['reply'].strip():
        raise ApiError(502,'Yapay zekâ planı tamamlayamadı. Tekrar dene.')
    result=chat_response(answer['reply'].strip(),'ai')
    data=dict(compare=compare,count=n,limit=limit,minimum=minimum,items=[],study=study,needs=needs)
    result['trip']=data
    stop_discounts={}
    if not compare:
        j=answer['no']
        if not short or j==-1:return result
        if not 0<=j<len(short):raise ApiError(502,'Yapay zekâ seçimi katalogla eşleşmedi. Tekrar dene.')
        _,cost,a,b,walk=short[j]
        orig_cost,cost,savings,disc_a,disc_b=eval_pair(a,b)
        stop_discounts={a:disc_a,b:disc_b}
        ids=[a,b]
        if 'ters' in old or re.search(r'(ders|calis|kahve|kafe).*?(sonra|ardindan).*?(yemek|restoran)',t):
            ids.reverse()
            data['reverse']=True
        applied_campaigns=[]
        for stop_id in ids:
            disc=stop_discounts[stop_id]
            if disc['savings']>0 and disc['campaign'] is not None:
                c=disc['campaign']
                applied_campaigns.append(dict(
                    id=c.get('id'),
                    businessId=stop_id,
                    title=c['title'],
                    discountText=c.get('discountText') or disc['parsed']['label'],
                    savings=int(disc['savings']*100),
                ))
        data.update(cost=cost,originalCost=orig_cost,savings=savings,remaining=(limit-cost if limit is not None else None),straight=walk,appliedCampaigns=applied_campaigns)
    result.update(mode='places',locationUsed=gps)
    for i in ids:
        b=places[i]
        disc=stop_discounts.get(i)
        applied=None
        if disc and disc['savings']>0 and disc['campaign'] is not None:
            c=disc['campaign']
            applied=dict(id=c.get('id'),title=c['title'],discountText=c.get('discountText') or disc['parsed']['label'])
        item_dict=dict(**info[i],lat=b['latitude'],lng=b['longitude'],category=b['categoryName'],sample=b.get('localSample',False))
        if disc and info[i]['price'] is not None:
            item_dict.update(
                originalPrice=info[i]['price']*n,
                savings=int(disc['savings']*100),
                discountedTotal=int(disc['finalTotal']*100),
                appliedCampaign=applied,
            )
        data['items'].append(item_dict)
        result['recommendations'].append(dict(business=b,campaigns=camps.get(i,[])[:3],matchedAmenities=[],reason=result['intro'],distanceKm=None))
    return result

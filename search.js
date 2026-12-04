(function(){
var box=document.querySelector('[data-search]');if(!box)return;var root=document.querySelector('[data-search-root]')||box;
var P=box.getAttribute('data-prefix')||'',HOME=box.hasAttribute('data-home'),PAGE=HOME?12:30,shown=PAGE;
var input=root.querySelector('input[type=search]'),form=root.querySelector('form.find'),list=(root.querySelector('.results')||root).querySelector('ol.tracks'),
rs=root.querySelector('.results')||root,out=rs.querySelector('output'),more=rs.querySelector('.tl-more'),moreBtn=rs.querySelector('.more-btn'),clr=root.querySelector('.clear-btn'),band=root.querySelector('.band.thin'),
chips=[].slice.call(root.querySelectorAll('.chip')),data=null,t=null;
function norm(s){return (s||'').toLowerCase().replace(/\s+/g,'')}
function esc(s){return String(s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function sel(){var c={};chips.forEach(function(b){if(b.getAttribute('aria-pressed')==='true')c[b.getAttribute('data-g')]=b.getAttribute('data-v')});return c}
function ok(it,words,c){if(c.c&&it.c.indexOf(c.c)<0)return false;if(c.j&&it.j.indexOf(c.j)<0)return false;if(c.k&&it.k!==c.k)return false;
for(var i=0;i<words.length;i++){if(it._n.indexOf(words[i])<0)return false}return true}
function href(it){if(it.code)return 'href="https://www.instagram.com/reel/'+esc(it.code)+'/" data-code="'+esc(it.code)+'" target="_blank" rel="noopener"';
if(it.ext)return 'href="'+esc(it.href)+'" target="_blank" rel="noopener"';return 'href="'+P+esc(it.href)+'"'}
var PLAY='<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>';
function row(it,i){return '<li style="--i:'+(i%PAGE)+'"><a '+href(it)+'><span class="ph">'+(it.img?'<img src="'+P+esc(it.img)+'" alt="" loading="lazy">':'<span class="noimg">블로그 글</span>')+'<span class="kind">'+(it.code?PLAY:'')+esc(it.k)+'</span></span><span class="tx"><b>'+esc(it.t)+'</b><small>'+esc((it.date||'').replace(/-/g,'.'))+'</small></span></a></li>'}
function params(q,c){var p=[];if(q)p.push('q='+encodeURIComponent(q));['c','j','k'].forEach(function(g){if(c[g])p.push(g+'='+encodeURIComponent(c[g]))});return p.join('&')}
function render(fresh){if(!data)return;var q=input.value.trim(),c=sel(),words=q.split(/\s+/).map(norm).filter(Boolean);
var res=data.filter(function(it){return ok(it,words,c)});var filtering=!!(q||c.c||c.j||c.k);
if(HOME){var was=rs.hidden;rs.hidden=!filtering;if(filtering&&was&&fresh){var off=0;[].forEach.call(document.querySelectorAll('.calls-row,header.top'),function(el){if(getComputedStyle(el).position==='sticky')off+=el.offsetHeight});var y=rs.getBoundingClientRect().top+scrollY-off-8;if(y>scrollY+40||y<scrollY)scrollTo({top:y,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'})}}
if(clr)clr.hidden=!filtering;
var what=[q,c.c,c.j,c.k].filter(Boolean).join(' · ');out.textContent=filtering?('“'+what+'” 찾은 사례 '+res.length+'건'):('전체 '+data.length+'건 · 최신순');
list.innerHTML=res.length?res.slice(0,shown).map(row).join(''):'<li class="empty">맞는 작업사례가 아직 없어요. 다른 말로 찾아보시거나 전화로 물어보세요.</li>';
var ps=params(q,c);
if(more){more.setAttribute('href',P+'posts/index.html'+(ps?'?'+ps:''));more.lastChild&&(more.querySelector('span').textContent=filtering?('찾은 사례 '+res.length+'건 전부 보기'):('작업사례 '+data.length+'건 전부 보기'))}
if(moreBtn)moreBtn.hidden=res.length<=shown;
if(!HOME&&history.replaceState)history.replaceState(null,'',location.pathname+(ps?'?'+ps:''));
if(fresh&&band){band.classList.remove('ff');void band.offsetWidth;band.classList.add('ff')}}
function later(){clearTimeout(t);t=setTimeout(function(){shown=PAGE;render(true)},140)}
input.addEventListener('input',later);
chips.forEach(function(b){b.addEventListener('click',function(){var on=b.getAttribute('aria-pressed')==='true',g=b.getAttribute('data-g');
chips.forEach(function(x){if(x.getAttribute('data-g')===g)x.setAttribute('aria-pressed','false')});b.setAttribute('aria-pressed',on?'false':'true');shown=PAGE;render(true)})});
if(form)form.addEventListener('submit',function(e){if(HOME){e.preventDefault();location.href=P+'posts/index.html'+(params(input.value.trim(),sel())?'?'+params(input.value.trim(),sel()):'')}else{e.preventDefault();input.blur()}});
if(moreBtn)moreBtn.addEventListener('click',function(){shown+=PAGE;render(false)});
var tg=root.querySelector('.chip-toggle');if(tg)tg.addEventListener('click',function(){var open=tg.getAttribute('aria-expanded')!=='true';tg.setAttribute('aria-expanded',open);tg.textContent=open?'접기':'차종 전체';tg.parentNode.classList.toggle('wrap',open)});
if(clr)clr.addEventListener('click',function(){input.value='';chips.forEach(function(x){x.setAttribute('aria-pressed','false')});shown=PAGE;render(true);input.focus()});
if(!HOME){var u=new URLSearchParams(location.search);if(u.get('q'))input.value=u.get('q');
['c','j','k'].forEach(function(g){var v=u.get(g);if(v)chips.forEach(function(b){if(b.getAttribute('data-g')===g&&b.getAttribute('data-v')===v)b.setAttribute('aria-pressed','true')})})}
fetch(P+'search.json').then(function(r){return r.json()}).then(function(d){d.forEach(function(it){it._n=norm(it.t+' '+(it.d||'')+' '+it.c.join(' ')+' '+it.j.join(' '))});data=d;
if(!HOME||input.value)render(false);else if(more)render(false)}).catch(function(){});
})();
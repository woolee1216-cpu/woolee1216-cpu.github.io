(function(){
var box=document.querySelector('[data-search]');if(!box)return;var root=document.querySelector('[data-search-root]')||box;
var P=box.getAttribute('data-prefix')||'',HOME=box.hasAttribute('data-home'),PAGE=HOME?8:30,shown=PAGE;
var input=root.querySelector('input[type=search]'),form=root.querySelector('form.find'),list=root.querySelector('ol.tracks'),
out=root.querySelector('output'),more=root.querySelector('.tl-more'),moreBtn=root.querySelector('.more-btn'),band=root.querySelector('.band.thin'),
chips=[].slice.call(root.querySelectorAll('.chip')),data=null,t=null;
function norm(s){return (s||'').toLowerCase().replace(/\s+/g,'')}
function esc(s){return String(s||'').replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function sel(){var c={};chips.forEach(function(b){if(b.getAttribute('aria-pressed')==='true')c[b.getAttribute('data-g')]=b.getAttribute('data-v')});return c}
function ok(it,words,c){if(c.c&&it.c.indexOf(c.c)<0)return false;if(c.j&&it.j.indexOf(c.j)<0)return false;
for(var i=0;i<words.length;i++){if(it._n.indexOf(words[i])<0)return false}return true}
function href(it){if(it.code)return 'href="https://www.instagram.com/reel/'+esc(it.code)+'/" data-code="'+esc(it.code)+'" target="_blank" rel="noopener"';
if(it.ext)return 'href="'+esc(it.href)+'" target="_blank" rel="noopener"';return 'href="'+P+esc(it.href)+'"'}
var PLAY='<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>';
function row(it,i){return '<li style="--i:'+(i%PAGE)+'"><a '+href(it)+'><span class="ph"><img src="'+P+esc(it.img)+'" alt="" loading="lazy"><span class="kind">'+(it.code?PLAY:'')+esc(it.k)+'</span></span><b>'+esc(it.t)+'</b><small>'+esc((it.date||'').replace(/-/g,'.'))+'</small></a></li>'}
function params(q,c){var p=[];if(q)p.push('q='+encodeURIComponent(q));if(c.c)p.push('c='+encodeURIComponent(c.c));if(c.j)p.push('j='+encodeURIComponent(c.j));return p.join('&')}
function render(fresh){if(!data)return;var q=input.value.trim(),c=sel(),words=q.split(/\s+/).map(norm).filter(Boolean);
var res=data.filter(function(it){return ok(it,words,c)});var filtering=!!(q||c.c||c.j);
out.textContent=filtering?('찾은 사례 '+res.length+'건'):('전체 '+data.length+'건 · 최신순');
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
if(!HOME){var u=new URLSearchParams(location.search);if(u.get('q'))input.value=u.get('q');
['c','j'].forEach(function(g){var v=u.get(g);if(v)chips.forEach(function(b){if(b.getAttribute('data-g')===g&&b.getAttribute('data-v')===v)b.setAttribute('aria-pressed','true')})})}
fetch(P+'search.json').then(function(r){return r.json()}).then(function(d){d.forEach(function(it){it._n=norm(it.t+' '+(it.d||'')+' '+it.c.join(' ')+' '+it.j.join(' '))});data=d;
if(!HOME||input.value)render(false);else if(more)render(false)}).catch(function(){});
})();
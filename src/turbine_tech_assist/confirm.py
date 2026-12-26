"""The popup that asks first, for forms with data-confirm and links with data-ask.
{name} in a form's question or detail is filled from what was typed in that field."""

CONFIRM_SCRIPT = (
    "<script>(function(){function ask(e){var form=e.type==='submit',"
    "t=form?e.target:e.target.closest&&e.target.closest('a[data-ask]'),"
    "s=document.querySelector('script[data-token]');"
    "if(!t||!window.HTMLDialogElement||(form?!t.hasAttribute('data-confirm')"
    "||t.dataset.sure:!s))return;e.preventDefault();if(form)e.stopImmediatePropagation();"
    "var o=t.dataset,d=document.createElement('dialog');d.className='confirm';"
    'd.innerHTML=\'<h2></h2><p></p><form method="post" enctype="multipart/form-data">'
    '<input type="hidden" name="csrf"><div class="actions"><button type="submit">'
    '</button><button type="button" class="quiet">Cancel</button></div></form>\';'
    "var f=d.querySelector('form'),p=d.querySelector('p'),"
    "b=d.querySelector('[type=submit]'),i;function fill(x){return form?"
    "x.replace(/[{]([a-z_]+)[}]/g,function(m,n){return t.elements[n]?"
    "t.elements[n].value.trim():''}):x}"
    "d.querySelector('h2').textContent=fill(form?o.confirm:o.ask);"
    "p.textContent=fill(o.detail||'');p.hidden=!o.detail;b.textContent=o.yes||'Yes';"
    "if(form?!t.hasAttribute('data-safe'):t.hasAttribute('data-danger'))"
    "b.className='danger';if(form)f.onsubmit=function(x){x.preventDefault();"
    "o.sure=1;d.close();t.requestSubmit()};else{"
    "f.action=o.action?s.dataset.home+o.action:t.href;"
    "f.elements.csrf.value=s.dataset.token;for(var k in o)"
    "if(k.indexOf('post')===0&&k.length>4){var h=document.createElement('input');"
    "h.type='hidden';h.name=k.slice(4).toLowerCase();h.value=o[k];f.appendChild(h)}"
    "if(o.field){var l=document.createElement('label');l.textContent=o.field;"
    "i=document.createElement('input');i.name=o.name||'name';i.required=true;"
    "i.maxLength=+o.max||100;i.value=o.value||'';i.placeholder=o.placeholder||'';"
    "l.appendChild(i);f.insertBefore(l,f.querySelector('.actions'))}}"
    "d.querySelector('.quiet').onclick=function(){d.close()};"
    "d.addEventListener('close',function(){d.remove()});"
    "document.body.appendChild(d);d.showModal();if(i)i.select()}"
    "document.addEventListener('submit',ask,true);"
    "document.addEventListener('click',ask)})()</script>"
)

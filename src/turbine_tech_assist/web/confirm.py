"""The popup that asks before a remove, for forms with data-confirm."""

CONFIRM_SCRIPT = (
    "<script>document.addEventListener('submit',function(e){var f=e.target;"
    "if(!f.hasAttribute('data-confirm')||f.dataset.sure||!window.HTMLDialogElement)"
    "return;e.preventDefault();e.stopImmediatePropagation();"
    "var d=document.createElement('dialog');d.className='confirm';"
    'd.innerHTML=\'<h2></h2><p></p><div class="actions"><button type="button" '
    'class="danger"></button><button type="button" class="quiet">Cancel'
    "</button></div>';d.querySelector('h2').textContent=f.dataset.confirm;"
    "var p=d.querySelector('p');p.textContent=f.dataset.detail||'';"
    "p.hidden=!f.dataset.detail;var b=d.querySelectorAll('button');"
    "b[0].textContent=f.dataset.yes||'Yes';b[0].onclick=function(){"
    "f.dataset.sure=1;d.close();f.requestSubmit()};b[1].onclick=function(){"
    "d.close()};d.addEventListener('close',function(){d.remove()});"
    "document.body.appendChild(d);d.showModal()},true)</script>"
)

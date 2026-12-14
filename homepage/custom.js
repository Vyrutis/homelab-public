
// switch tabs when a link points to #tabname
(function(){
  function go(){var h=decodeURIComponent(location.hash.slice(1)).toLowerCase();if(!h)return;
    var b=[].find.call(document.querySelectorAll("button[role=tab],#tabs button,li button"),function(x){return x.textContent.trim().toLowerCase()===h});
    if(b&&b.getAttribute("aria-selected")!=="true")b.click();}
  window.addEventListener("hashchange",go);
  document.addEventListener("click",function(e){var a=e.target.closest&&e.target.closest("a[href^=\"#\"]");
    if(a){e.preventDefault();history.replaceState(null,"",a.getAttribute("href"));go();window.scrollTo(0,0);}},true);
})();

// Home tab: hide the duplicate tab bar and the "Browse" heading
(function(){
  function fix(){
    var tabs=document.querySelectorAll("[role=tab]");
    if(tabs.length){
      var bar=tabs[0].closest("ul,[role=tablist],nav")||tabs[0].parentElement;
      var sel=[].find.call(tabs,function(t){return t.getAttribute("aria-selected")==="true"});
      var home=sel&&sel.textContent.trim().toLowerCase()==="home";
      bar.style.display=home?"none":"";
    }
    document.querySelectorAll("h1,h2,h3,button,span,div").forEach(function(e){
      if(e.children.length===0&&e.textContent.trim()==="Browse"&&!e.closest("a")){
        var h=e.closest("button,h2,h3")||e; h.style.display="none";
      }});
  }
  new MutationObserver(fix).observe(document.documentElement,{childList:true,subtree:true,attributes:true,attributeFilter:["aria-selected"]});
  window.addEventListener("hashchange",fix);fix();
})();

const root=document.getElementById("public-posts");
const count=document.getElementById("post-count");
const more=document.getElementById("load-more");
const queryInput=document.getElementById("public-query");
const typeInput=document.getElementById("public-type");
document.getElementById("year").textContent=new Date().getFullYear();
const pageSize=12;
let offset=0;
let total=0;
let loading=false;
function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=String(text??"");return e}
function typeLabel(type){return ({news:"خبر",analysis:"تحليل",opinion:"رأي",statement:"بيان",correction:"تصحيح"})[type]||type}
function dateLabel(value){if(!value)return "";const d=new Date(value);return Number.isNaN(d.getTime())?value:d.toLocaleDateString("ar-DZ",{dateStyle:"long"})}
function postCard(post){const card=make("article","post-card"),meta=make("div","post-meta"),type=make("span","post-type",typeLabel(post.content_type));meta.append(type,make("span","",dateLabel(post.published_at)));card.append(meta,make("h3","",post.title));if(post.excerpt)card.append(make("p","",post.excerpt));const link=make("a","","قراءة المقال ←");link.href="/news/"+encodeURIComponent(post.slug);card.append(link);return card}
async function load(reset=true){if(loading)return;loading=true;more.disabled=true;if(reset){offset=0;root.replaceChildren(make("div","loading-state","جارٍ تحميل المنشورات..."))}try{const params=new URLSearchParams({limit:String(pageSize),offset:String(offset)});const q=queryInput.value.trim();if(q)params.set("q",q);if(typeInput.value)params.set("content_type",typeInput.value);const response=await fetch("/api/public/articles?"+params);if(!response.ok)throw new Error("تعذر تحميل المنشورات");const posts=await response.json();total=Number(response.headers.get("X-Total-Count")||0);if(reset)root.replaceChildren();if(reset&&!posts.length){root.append(make("div","empty-public","لا توجد منشورات مطابقة. جرّب كلمة أخرى أو أعد ضبط البحث."))}else for(const post of posts)root.append(postCard(post));offset+=posts.length;count.textContent=total+" منشور";more.hidden=offset>=total;more.disabled=false}catch(error){if(reset)root.replaceChildren();root.append(make("div","empty-public",error.message));more.hidden=true}finally{loading=false;more.disabled=false}}
document.getElementById("public-search").addEventListener("submit",event=>{event.preventDefault();load(true)});
document.getElementById("public-reset").addEventListener("click",()=>{queryInput.value="";typeInput.value="";load(true)});
more.addEventListener("click",()=>load(false));
load(true);
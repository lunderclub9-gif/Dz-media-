# DZ MEDIA — تعليمات تسليم العمل للوكيل التالي

اقرأ هذا الملف قبل تعديل المستودع حتى تستطيع متابعة المشروع دون الاعتماد على محادثة سابقة.

## المستودع والفروع
- Repository: lunderclub9-gif/Dz-media-
- Stable baseline: main
- Current development branch: feature/news-radar-mvp
- Draft Pull Request: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- آخر تحقق للدفعة السادسة: GitHub Actions run **47394885028**، SUCCESS على Ubuntu وWindows، 41 passed لكل نظام.
- لا توجد نتيجة فحص حي للمصادر ولا تشغيل على جهاز Windows الخاص بالمستخدم حتى الآن.
- لا تدمج إلى main دون مراجعة صريحة.
- لا تحذف أو تعِد كتابة وثائق موجودة بلا سبب.

## القرارات الثابتة
- التشغيل Hybrid، والميزانية 0 DZD قدر الإمكان، والواجهات Web + Windows Desktop.
- التغطية لجميع الجزائر دون تفضيل جغرافي.
- الهوية السياسية والسياسة التحريرية موثقتان في docs/EDITORIAL_POLICY.md.
- بناء محرك الأخبار قبل الموقع.
- لا نشر آلي في MVP؛ كل مادة تحتاج مراجعة بشرية.
- كل خبر يحتفظ بالمصدر والرابط والتواريخ.
- لا أسرار أو مفاتيح API في Git.
- الخدمة الحالية محلية فقط ولا تحتوي مصادقة؛ لا تعرضها للإنترنت.

## اقرأ بالترتيب
1. README.md
2. docs/MASTER_PLAN.md
3. docs/ARCHITECTURE.md
4. docs/EDITORIAL_POLICY.md
5. docs/ROADMAP.md
6. docs/DATA_MODEL.md
7. docs/BUILD_LOG.md
8. docs/SOURCE_REGISTRY.md
9. services/news-radar/README.md

## Automatic Ingestion Scheduler
- Config: DZ_NEWS_RADAR_AUTO_INGEST_ENABLED (default false) and DZ_NEWS_RADAR_AUTO_INGEST_INTERVAL_MINUTES (15–1440, default 60).
- scheduler.py runs ingestion in asyncio.to_thread inside FastAPI lifespan.
- GET /api/scheduler/status reports enabled, interval, eligible sources, and latest run.
- Dashboard overview displays schedule state.
- Only enabled sources with reuse_policy link_only/summary_only/licensed are fetched; unknown is always skipped.
- Run one Uvicorn worker when enabled to avoid duplicate loops.
- Latest scheduler + source permission CI run **47402006756**: 83 passed on Ubuntu and Windows; JavaScript checks passed.
- No real sources are approved yet, so scheduler does zero network requests until an operator records permission.

## Source Permission Gate
- sources.reuse_policy: unknown / link_only / summary_only / licensed.
- New sources default unknown and ingestion skips them.
- Promotion requires permission_note (10+ chars) and terms_url or permission_reference.
- source_permission_history stores each policy/basis change.
- link_only collects title/date/link only; RSS description is not stored.
- summary_only/licensed can store RSS summary; AI may only use those summaries.
- POST /api/sources/check is a technical check only, not legal permission.
- No actual publisher is approved yet; candidate sources remain unverified.
- Latest permission-gate CI run **47400695265**: 79 passed on Ubuntu and Windows; JavaScript checks passed.

## الحالة التقنية
خدمة FastAPI + SQLite في services/news-radar.

الموجود:
- إدارة مصادر RSS/Atom يدوياً وجمع يدوي وحفظ metadata ومنع تكرار canonical URLs.
- سجل تشغيل وأخطاء.
- API للصحة والمصادر والمقالات والجمع وسجل التشغيل.
- GET /api/articles يدعم البحث والفلاتر والترتيب والصفحات.
- فاحص مرشحين: POST /api/sources/check؛ سجل فحوصاته: GET /api/feed-checks.
- الفاحص يستخدم GET فقط، User-Agent، timeout، 3 تحويلات كحد أقصى، allowlist مضيفين، ويتحقق من XML/Atom وHTTP status.
- فاحص RSS لا يخزن المقالات ولا يضيف المصادر إلى الجداول الأساسية.
- feed_checks يحتفظ بوقت الفحص وبيانات القناة والنتيجة وسبب الفشل.
- اختبارات الفاحص وAPI: CI ناجح، 33 passed و1 warning.
- نطاق التبعيات: FastAPI >=0.115,<0.120 وHTTPX >=0.27,<0.29.

## القيود والمخاطر
- لا توجد مصادر حقيقية معتمدة بعد؛ سياسة reuse_policy default unknown تمنع جمعها حتى يسجل أساس الإذن.
- allowlist الحالية مخصصة للمضيفين المرشحين فقط؛ لا توسعها بلا مراجعة أمنية.
- فحص XML لا يعني موافقة الناشر على الجمع أو إعادة الاستخدام.
- الفاحص يقرأ الاستجابة عبر streaming ويوقفها عند 2 MiB؛ لا يزال تشغيله محصوراً بالمضيفين المدرجين.
- الخدمة لا تحتوي مصادقة؛ localhost فقط.
- لا يوجد فحص حي للمصادر حتى الآن.

## Backup and Restore
- backups.py uses SQLite online backup API, integrity_check, and local backups directory beside the DB.
- GET /api/backups; POST /api/backups; POST /api/backups/{filename}/restore with confirmation="RESTORE".
- Restore creates a pre-restore safety snapshot, restores the chosen DB, reinitializes schema, and revokes all admin sessions.
- Filename regex prevents traversal; corrupt backup is rejected and rollback is attempted.
- Dashboard panel supports create/list/restore.
- Files are unencrypted and contain all DB records; keep private, never commit to Git.
- No scheduler, retention, cloud backup, or encryption.

## Authentication
- Single administrator account; first-run setup via /api/auth/setup.
- Password hashing uses hashlib.scrypt; session token random and stored as SHA-256 digest in admin_sessions.
- Middleware protects all /api/* except public routes, auth bootstrap/login/logout, and /api/health. /docs and /openapi.json protected.
- Cookie HttpOnly + SameSite Strict + Secure on HTTPS, default 12-hour TTL.
- 5 failed login attempts per username per 15 minutes triggers 15-minute lockout.
- Dashboard login overlay supports first-run setup/login/logout and password change.
- CLI recovery: dz-news-radar-reset-password --username admin; revokes existing sessions without deleting data.
- auth_required defaults true in get_settings; Settings default false only for test construction. .env.example sets true.
- no email recovery, no multiple accounts or roles.
- CI run 47399194182: Ubuntu and Windows SUCCESS, 70 passed each. Backup/restore latest run 47399673680: Ubuntu SUCCESS, 73 passed; Windows still running at documentation time.

## Public Website + Website Manager
- Public root redirects to /site; public article page /news/{slug}.
- public/index.html and article.html use vanilla JS and textContent; no frontend build chain.
- published_posts stores an immutable snapshot of an approved editorial draft.
- publication_logs records publish/unpublish/republish actions.
- POST /api/publications only accepts drafts with status approved and at least one linked source.
- GET /api/public/articles exposes published posts only; unpublished posts return 404.
- Admin dashboard has a website manager for manual publish, unpublish, and republish.
- No scheduler, social publishing, sitemap/RSS, author pages, or production deployment.
- Public pages are public by design; admin dashboard and write APIs currently have no authentication. Keep the admin service local only until authentication is implemented.

## Event Intelligence
- event_suggestions.py performs deterministic title-token similarity; no AI or full article bodies.
- GET /api/events/suggestions returns groups from up to 200 unassigned articles, only from verified source policies, with distinct-source and time-window checks.
- POST /api/events/accept-suggestion creates an event only after an explicit editor action; all attached articles are marked context, not independent.
- Dashboard displays suggestions and prompts the editor to review/edit the event title before acceptance.
- False positives and missed paraphrases are expected; all links and relation types require human review.
- Run **47402574942**: 87 passed on Ubuntu and Windows, JS checks passed.

## Event Intelligence
- news_events وevent_articles.
- API: GET/POST /api/events، GET/PATCH /api/events/{id}، POST/DELETE ربط المقالات.
- relation_type: independent / syndicated / official_statement / context.
- independent_source_count يعد المصادر التي صنفها المحرر independent فقط، ويحتسب المصدر مرة واحدة.
- تجميع يدوي؛ لا يوجد matching آلي.
- لوحة التحكم تعرض الأحداث وتفاصيلها وروابط التغطية وحالتها.

## Editorial Workspace
- editorial_drafts وdraft_sources وeditorial_reviews وeditorial_draft_revisions.
- API للمسودات، روابط المصادر، الإرسال للمراجعة، والقرارات.
- submit يتطلب مصدراً واحداً على الأقل.
- approved لا ينشر المحتوى؛ لا توجد واجهة نشر.
- التعديل يحفظ النص السابق في editorial_draft_revisions.
- المراجعات محفوظة append-only.
- لا يوجد AI writing/summarization حالياً، ولا مصادقة؛ reviewer_name غير موثق.
- CI run **47396733343** على آخر كود تحرير: Ubuntu وWindows SUCCESS، 52 passed لكل نظام، وفحص JavaScript نجح.

## لوحة التحكم Web
- واجهة HTML/CSS/JavaScript عربية RTL خفيفة داخل package static.
- /dashboard للوحة و/assets للملفات الثابتة، والجذر يحول إليها.
- أقسام dashboard/articles/sources/categories/checker.
- تعرض الأخبار وتسمح بالفلاتر والصفحات والإسناد اليدوي للتصنيف.
- إدارة المصادر والتصنيفات وفحص RSS وسجل الفحوصات.
- لا تحتاج Node لتشغيل التطبيق؛ Node يستخدم فقط في CI للتحقق من syntax.
- لا توجد مصادقة؛ localhost فقط.
- GitHub Actions run **47395493447**: Ubuntu وWindows نجحا؛ node --check و42 اختبار pytest لكل نظام.

## AI Assist
- ai_assistant.py adapter لـGemini Developer API.
- AI disabled by default؛ يتطلب AI_ENABLED=true وGEMINI_API_KEY وموافقة صريحة DZ_NEWS_RADAR_AI_FREE_TIER_DATA_CONSENT=true.
- default model gemini-3.8-flash قابل للتغيير عبر DZ_NEWS_RADAR_GEMINI_MODEL.
- endpoints /api/ai/status، /api/ai/summarize، /api/ai/draft، /api/ai/runs.
- يرسل حتى 5 مقالات، metadata عامة فقط (title, RSS summary excerpt, source, date, URL).
- لا يرسل body الكامل أو المسودات غير المنشورة، ولا يخزن prompts أو outputs.
- لا يوجد auto-save؛ المستخدم يحول الاقتراح إلى مسودة يدوياً.
- free tier قد يستخدم البيانات لتحسين Google products؛ لا تفعّل الموافقة دون قراءة الشروط.
- daily cap افتراضي 20، no retry، لا يوجد استدعاء فعلي في CI؛ tests mocked.
- run 47398016322: 64 passed Ubuntu وWindows؛ run **47398162445** مع AI UI: 64 passed Ubuntu وWindows، وفحص JavaScript ناجح.

## مساحة التحرير والمراجعة
- جدول editorial_drafts للمسودات مع نوع المحتوى واللغة والحالة.
- draft_sources يربط كل مسودة بمقالات المصدر وملاحظات الإسناد.
- editorial_reviews يحفظ قرارات المراجعة وملاحظاتها وتاريخها.
- API لإنشاء المسودة وتعديلها وإرفاق المصادر وإرسالها للمراجعة واعتمادها أو رفضها أو طلب تعديلات.
- editorial_draft_revisions يحفظ النص السابق قبل كل تعديل، والواجهة تعرض سجل النسخ.
- لا يمكن إرسال مسودة للمراجعة دون مصدر واحد على الأقل.
- بعد الاعتماد لا يتم النشر تلقائياً؛ يوجد Website Manager للنشر اليدوي فقط بعد الموافقة.
- واجهة dashboard تعرض المسودات والمصادر وسجل المراجعة.
- لا يوجد توليد AI أو تلخيص آلي حتى الآن، ولا توجد مصادقة؛ اسم المراجع المدخل ليس هوية موثقة.

## التصنيف التحريري
- 12 تصنيفاً عربياً افتراضياً في جدول categories.
- API لإدارة التصنيفات وأرشفتها، وإسناد تصنيف يدوي لكل مقال.
- articles.category_id اختياري مع ترقية SQLite دون حذف البيانات.
- الفلترة حسب category slug وإرجاع category_name/category_slug.
- لا يوجد تصنيف آلي؛ المراجعة اليدوية مطلوبة.
- GitHub Actions run **47394885028** على أحدث commit برمجي: Ubuntu وWindows نجحا، **41 passed لكل نظام**، وتحذير واحد.

## الخطوات التالية بالترتيب
1. إضافة مصادقة محلية وصلاحيات للمحرر والمراجع قبل أي تعريض للشبكة.
2. تحسين جودة AI citations والادعاءات، مع مراقبة الحصص وتوفير بديل اختياري عند الحاجة.
3. اقتراحات آلية للأحداث والكيانات مع بقاء الربط والمراجعة البشرية.
4. الحصول على موافقات الناشرين والتحقق من شروط الخلاصات قبل أي جمع حي.
5. استكمال صفحات السياسة التحريرية والتصحيحات وSEO وSitemap/RSS.
6. النسخ الاحتياطية واختبار الاستعادة.
7. Social Publisher عبر واجهات رسمية فقط.
8. تغليف واجهة الإدارة إلى Windows عبر Tauri بعد استقرار المنتج.

## أسلوب العمل
- تغييرات صغيرة واختبارات لكل منطق جديد.
- لا تدّع نجاح اختبار لم يتم تشغيله.
- بعد كل دفعة حدّث BUILD_LOG.md وROADMAP.md وAGENT_HANDOFF.md، وSOURCE_REGISTRY عند تغيير حالة المصادر.
- اترك main مستقراً، واستخدم Pull Request للمراجعة.



## تحديث الحالة المعتمد — 2026-12-04 (بعد الدفعة الثامنة عشرة)
هذا القسم هو المرجع الأحدث عند تعارضه مع ملاحظات الحالة القديمة أعلاه.
- فرع التطوير: `feature/news-radar-mvp`، والـPR #1 ما زال Draft ومفتوحاً؛ لا تدمج إلى `main` دون مراجعة صريحة.
- HEAD قبل الدفعة: `fe5f0addd2ee35b6d361b1fe4605ebc370f8d68a`.
- آخر اختبار News Radar معروف: run `47402574942` نجح على Ubuntu وWindows، 87 passed لكل نظام، وفحوص JavaScript نجحت.
- Desktop Windows run `47404386012`: اكتملت جميع الخطوات بنجاح، بما فيها PyInstaller sidecar smoke test وTauri NSIS installer ورفع artifact. هذا نجاح بناء CI، وليس اختبار تثبيت على جهاز المستخدم.
- دفعة 18: أضيف بحث الأرشيف العام، فلترة نوع المادة، تحميل تدريجي، RSS وSitemap وrobots.txt وSEO أساسي لصفحات المقال. نتيجة CI لهذه الدفعة يجب قراءتها قبل اعتبارها مكتملة.
- لا توجد مصادر ناشر حقيقية معتمدة. لا تفعّل TSA أو Ennahar أو El Watan أو APS دون مراجعة الحقوق والحصول على أساس إذن موثق؛ وجود RSS لا يعني الإذن.
- لا توجد موافقة مكتوبة من الناشرين، ولا فحص حي موثق من بيئة التطبيق حتى الآن.
- لا يوجد اختبار تثبيت على جهاز المستخدم Windows 11 / 4GB RAM، ولا قياس RAM فعلي.
- لوحة الإدارة محمية بحساب مدير محلي واحد؛ لا توجد أدوار متعددة ولا نشر اجتماعي رسمي. لا تنشر لوحة الإدارة على الإنترنت.
- النسخ الاحتياطية غير مشفرة. يجب حمايتها وعدم إضافتها إلى Git.
- عند متابعة العمل: اقرأ README والوثائق، افحص HEAD والـPR والـActions أولاً، ثم اختبر التغييرات قبل دفعة جديدة. حدّث هذا الملف وBUILD_LOG وROADMAP في كل دفعة.


### تحقق الدفعة 18 — تحديث 2026-12-04
- Commit التحقق: `24b8c1d425024b873723907eacc77a23c24d058d`.
- CI run `47412356211`: Ubuntu + Windows SUCCESS، 90 passed و1 warning لكل نظام؛ node --check نجح لملفات dashboard وpublic site.
- تم إصلاح فشل الاختبار الأول: TestClient يولّد `http://testserver` وليس HTTPS.
- Windows installer run `47412356284` ما زال قيد التنفيذ وقت هذا التحديث. راجع حالة NSIS ورفع artifact قبل تسليم رابط جديد.
- تغييرات الدفعة: بحث الأرشيف، فلتر نوع المادة، تحميل تدريجي، RSS، Sitemap، robots.txt، canonical وOpen Graph metadata.


### دفعة الشفافية العامة — 2026-12-04
- صفحة /editorial-policy أصبحت متاحة للزوار وتعرض قواعد التحقق والإسناد والذكاء الاصطناعي وحقوق النشر والتصحيح.
- الصفحة الرئيسية تصرح بأن التوجه السياسي للمنصة مساند لـRCD، وأن DZ MEDIA لا تقدم نفسها كمنصة محايدة حزبياً.
- تم ربط صفحة السياسة في التنقل والتذييل وإضافتها إلى Sitemap.
- اختبارات هذه الدفعة تنتظر CI.


### تحقق دفعة السياسة التحريرية — 2026-12-04
- Commit الاختبارات: `059cd1abfece1d75fad94e7c2775ff7c39473f5d`.
- CI run `47413537050`: Ubuntu وWindows SUCCESS، **90 passed, 1 warning** لكل نظام، وفحوص JavaScript نجحت.
- صفحة /editorial-policy تعرض الإفصاح السياسي المساند لـRCD وقواعد التغطية والتحقق والإسناد والذكاء الاصطناعي وحقوق النشر والتصحيح.
- Desktop build run `47413536920` قيد التنفيذ وقت التوثيق؛ افحص نتيجة NSIS ورفع artifact.

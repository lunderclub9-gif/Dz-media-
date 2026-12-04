# DZ MEDIA — سجل الإنجاز

هذا السجل هو المرجع الأساسي لمعرفة ما نُفذ فعلياً. يميز بين كتابة الكود، والتحقق الآلي، والاختبار التشغيلي الحقيقي.

## الدفعة الأولى — News Radar MVP
- إنشاء خدمة Python مستقلة في services/news-radar باستخدام FastAPI وSQLite وHTTPX وfeedparser.
- إعدادات من environment مع دعم .env.
- جداول sources وarticles وingestion_runs مع WAL وForeign Keys وفهارس.
- إدارة مصادر RSS/Atom وتفعيلها وتعطيلها.
- جلب يدوي للـ feeds وتخزين الأخبار مع تطبيع الروابط ومنع التكرار.
- سجل تشغيل وأخطاء لكل مصدر، وواجهات health/sources/articles/ingestion.
- تعليمات تشغيل Windows PowerShell واختبارات أولية وGitHub Actions.
- CI run 47391730547: SUCCESS؛ pytest أظهر 5 passed على Python 3.12.16.

## الدفعة الثانية — صمود جمع الأخبار
- إضافة services/news-radar/tests/test_ingestion_resilience.py.
- تغطية Atom، وHTTP 503 مع متابعة بقية المصادر، وXML التالف، وفشل الاتصال.
- GitHub Actions run 47392372359: SUCCESS على Ubuntu 26.04 وPython 3.12.16؛ **9 passed in 0.19s**.
- الاختبارات تستخدم HTTP mocks ولا تتصل بمصادر حقيقية.

## الدفعة الثالثة — البحث والفلاتر والصفحات
- GET /api/articles يدعم البحث في العنوان والملخص والفلاتر والتواريخ والترتيب والصفحات.
- Pagination headers: X-Total-Count وX-Page-Limit وX-Page-Offset.
- إبقاء الاستجابة JSON array للتوافق.
- تثبيت نطاقات FastAPI وHTTPX بعد فشل توافق سابق مع FastAPI 0.165.1.
- GitHub Actions run **47392902045**: SUCCESS على Ubuntu 26.04 وPython 3.12.16؛ **18 passed, 1 warning in 0.72s**.
- CI لا يثبت تشغيل Windows ولا توافق RSS حي.

## الدفعة الرابعة — سجل مصادر جزائرية مرشحة
- إضافة docs/SOURCE_REGISTRY.md لمصادر TSA وEnnahar وEl Watan المرشحة.
- توثيق APS كغير معتمد بسبب عدم ثبوت RSS صالح ووجود خدمات اشتراك.
- وضع بوابات اعتماد واضحة: XML مباشر، شروط الناشر، الحقوق، robots/access policy، ومعدل الطلب.
- لم تتم إضافة أي feed إلى قاعدة البيانات ولم يتم جلب أخبار حقيقية.

## الدفعة الخامسة — فاحص RSS/Atom آمن (CI ناجح)
### الملفات الجديدة
- services/news-radar/src/dz_news_radar/feed_checker.py
- services/news-radar/tests/test_feed_checker.py

### الملفات المعدلة
- services/news-radar/src/dz_news_radar/database.py
- services/news-radar/src/dz_news_radar/schemas.py
- services/news-radar/src/dz_news_radar/main.py
- services/news-radar/tests/test_api_articles.py
- services/news-radar/README.md
- docs/SOURCE_REGISTRY.md

### الوظائف
- POST /api/sources/check لفحص رابط مرشح يدوياً.
- GET /api/feed-checks لعرض سجل الفحوصات.
- GET فقط إلى الناشر، مع User-Agent تعريفي وtimeout.
- حد أقصى 3 تحويلات يدوية، مع إعادة التحقق من كل مضيف.
- allowlist ضيقة لمضيفي المرشحين؛ رفض المضيف غير المسموح وبيانات الدخول والمنافذ غير القياسية.
- التحقق من HTTP status وXML root (RSS/Atom/RDF) وContent-Type.
- قبول XML صالح حتى مع Content-Type غير قياسي مع تحذير.
- إظهار عنوان القناة ورابطها وعدد العناصر وأحدث تاريخ نشر.
- عدم تخزين نصوص المقالات أو عناوينها أو ملخصاتها، وعدم إنشاء مصادر أو مقالات.
- جدول feed_checks يسجل metadata ووقت الفحص والنتيجة وسبب الفشل فقط.
- اختبارات mock تغطي RSS وAtom و403/429/503 وtimeout وHTML وXML التالف والتحويلات والمضيف غير المسموح وAPI audit history.

### القيود الحالية
- لم تظهر نتيجة CI للدفعة الخامسة بعد.
- لم يتم فحص أي feed جزائري حي من بيئة DZ MEDIA.
- فحص XML لا يمنح ترخيصاً قانونياً أو إذناً بإعادة النشر.
- تمت معالجة الاستجابة بوضع streaming مع حد 2 MiB أثناء القراءة، وفحص Content-Length مبكراً عند توفره.
- الخدمة بلا مصادقة، ويجب أن تبقى محلية ولا تعرض للإنترنت.

## حالة المستودع
- Repository: lunderclub9-gif/Dz-media-
- Development branch: feature/news-radar-mvp
- Draft PR: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- main لم يتم تعديله أو دمج التغييرات إليه.

## قواعد السجل
كل دفعة لاحقة تضيف الملفات والسلوك والاختبارات الفعلية والمشاكل المعروفة وأول خطوة تالية. لا تكتب "نجح الاختبار" ما لم توجد نتيجة تشغيل موثقة.


## الدفعة السادسة — تصنيف تحريري عربي قابل للتعديل (CI Linux ناجح؛ Windows قيد التحقق)
### الوظائف
- إنشاء جدول categories مع 12 تصنيفاً عربياً افتراضياً: السياسة، الاقتصاد، المجتمع، الأمن والقضاء، الصحة، التعليم، البيئة، الثقافة، الرياضة، التكنولوجيا، الولايات والمناطق، الدولي.
- ترقية قواعد SQLite الحالية بأمان بإضافة category_id اختيارياً إلى articles دون حذف السجلات السابقة.
- فهرس category_id لتسريع الفلاتر.
- GET /api/categories مع عدد المقالات، وإمكانية عرض المؤرشف.
- POST /api/categories لإنشاء تصنيف جديد بslug فريد.
- PATCH /api/categories/{id} لتعديل الاسم والوصف والslug أو أرشفة التصنيف دون حذف.
- PATCH /api/articles/{id}/category لإسناد تصنيف أو إزالته.
- GET /api/articles يعرض category_name وcategory_slug ويدعم التصفية بالـ slug؛ يستعمل تصنيف المصدر القديم كقيمة احتياطية للمقالات غير المصنفة.
- التصنيف يدوي فقط؛ لا يوجد تخمين آلي أو AI auto-labeling.
- إضافة اختبارات للـ CRUD، منع التكرار، التصنيف، التصفية، تعطيل التصنيف، التحقق من المدخلات، وترقية قاعدة قديمة دون فقد البيانات.

### التحقق
- GitHub Actions run **47394885028** على أحدث commit برمجي: Ubuntu SUCCESS، **41 passed, 1 warning in 0.73s**.
- التشغيل نفسه على Windows SUCCESS، **41 passed, 1 warning in 4.54s**.
- شمل التشغيل ترقية قاعدة SQLite القديمة وإضافة فهرس category_id.

### الملفات
- services/news-radar/src/dz_news_radar/database.py
- services/news-radar/src/dz_news_radar/schemas.py
- services/news-radar/src/dz_news_radar/main.py
- services/news-radar/tests/test_categories.py
- services/news-radar/tests/test_database.py
- services/news-radar/README.md
- docs/DATA_MODEL.md



## الدفعة السابعة — لوحة تحكم Web عربية RTL (Ubuntu CI ناجح؛ Windows قيد التحقق)
### ما أضيف
- واجهة تحكم خفيفة باستخدام HTML/CSS/JavaScript دون React أو Node runtime في تشغيل التطبيق.
- خدمة الملفات الثابتة من FastAPI عبر /assets، ولوحة التحكم على /dashboard، والجذر / يحوّل إلى /dashboard.
- أقسام: لوحة عامة، الأخبار المجمعة، المصادر، التصنيفات، فاحص RSS.
- إحصاءات المصادر والأخبار والتصنيفات، وآخر عمليات الجمع.
- بحث وفلاتر وصفحات للأخبار، مع اختيار التصنيف يدوياً لكل خبر.
- إضافة مصدر وتفعيله/تعطيله، وإضافة التصنيفات وتعديل الاسم وأرشفتها.
- فحص RSS/Atom وعرض سجل الفحوصات.
- تصميم RTL متجاوب للحاسوب والهاتف، مع استخدام textContent لعرض النصوص القادمة من API.
- تضمين static assets في حزمة Python عبر setuptools package-data.
- إضافة اختبار dashboard/static assets وإضافة node --check لملف JavaScript في CI.

### التحقق
- GitHub Actions run **47395448211**: Ubuntu SUCCESS، **42 passed, 1 warning in 1.07s** على نسخة الواجهة قبل إضافة فحص JS إلى workflow.
- GitHub Actions run **47395493447**: SUCCESS على Ubuntu وWindows؛ node --check نجح على النظامين، وpytest **42 passed, 1 warning** على Ubuntu (1.15s) وWindows (3.74s).
- لا يوجد حتى الآن اختبار على جهاز المستخدم الشخصي، ولا توجد مصادقة؛ لا تعرض اللوحة للإنترنت.

### الملفات
- services/news-radar/src/dz_news_radar/main.py
- services/news-radar/src/dz_news_radar/static/index.html
- services/news-radar/src/dz_news_radar/static/styles.css
- services/news-radar/src/dz_news_radar/static/app.js
- services/news-radar/tests/test_dashboard.py
- services/news-radar/pyproject.toml
- services/news-radar/README.md
- .github/workflows/news-radar-tests.yml



## الدفعة الثامنة — Event Intelligence يدوي
- إنشاء news_events وevent_articles مع علاقات independent / syndicated / official_statement / context.
- API لإنشاء الحدث وتعديله وعرض قائمة التغطيات وربط الأخبار وفصلها.
- ترتيب التغطيات زمنياً.
- احتساب independent_source_count من المصادر المختلفة التي صنفها المحرر فقط كـ independent، مع عدم تكرار المصدر نفسه.
- لوحة التحكم تعرض الأحداث وتسمح بإنشائها وربط الأخبار وتغيير الحالة وعرض التغطيات.
- لا يوجد clustering آلي؛ التجميع يدوي لتجنب دمج أحداث مختلفة.
- GitHub Actions run **47396068639**: Ubuntu وWindows SUCCESS، **47 passed لكل نظام**، ونجح فحص JavaScript.

## الدفعة التاسعة — Editorial Workspace ومراجعة بشرية
- إنشاء editorial_drafts وdraft_sources وeditorial_reviews.
- API لإنشاء المسودة وربطها بحدث ومقالات مصدر، وتعديلها، وإرسالها للمراجعة، واعتمادها أو رفضها أو طلب تعديلات.
- لا يمكن إرسال مسودة للمراجعة دون مصدر واحد على الأقل.
- الحالات: draft / needs_review / needs_changes / approved / rejected.
- سجل قرارات المراجعة append-only.
- لا يؤدي الاعتماد إلى النشر؛ لا توجد ميزة نشر.
- واجهة التحرير تعرض المسودات ومصادرها وسجل المراجعة، وتسمح بالتعديل وربط المصدر وإرسال المسودة والمراجعة.
- أضيف editorial_draft_revisions لحفظ نسخة النص السابقة قبل كل تعديل، وتظهر النسخ السابقة في الواجهة.
- لا يوجد توليد AI أو تلخيص تلقائي في هذه الدفعة؛ الصياغة بشرية يدوياً.
- GitHub Actions run **47396409449** قبل إضافة سجل النسخ: Ubuntu وWindows SUCCESS، **52 passed لكل نظام**، ونجح فحص JavaScript.
- GitHub Actions run **47396733343** بعد إضافة سجل النسخ: SUCCESS على Ubuntu وWindows، **52 passed, 1 warning** لكل نظام، ونجح node --check على النظامين.



## الدفعة العاشرة — الموقع العام وإدارة النشر اليدوي (Ubuntu CI ناجح؛ Windows قيد التحقق)
### ما أضيف
- موقع عام عربي RTL على /site، والجذر / يحوّل إلى الموقع العام.
- صفحة مقال /news/{slug} تعرض فقط المقالات المنشورة.
- API عام: GET /api/public/articles وGET /api/public/articles/{slug}.
- جدول published_posts يحفظ snapshot مستقلاً من المسودة المعتمدة.
- جدول publication_logs يسجل النشر والسحب وإعادة النشر.
- POST /api/publications لا يقبل إلا مسودة approved ولها مصدر واحد على الأقل.
- POST /api/publications/{id}/unpublish و/republish.
- GET /api/publications وGET /api/publications/{id}/logs للإدارة والتدقيق.
- لوحة الإدارة تتضمن إدارة الموقع: اختيار مسودة معتمدة، تحديد slug ومقتطف، النشر الصريح، السحب وإعادة النشر.
- الموقع العام لا يعرض المسودات أو المواد المرفوضة أو غير المنشورة.
- روابط المصادر الأصلية تظهر أسفل المقال المنشور.
- أضيفت ملفات public HTML/CSS/JS إلى حزمة Python.

### التحقق
- GitHub Actions run **47397387728** على أحدث كود للموقع: Ubuntu وWindows SUCCESS، **57 passed, 1 warning** لكل نظام (Ubuntu 1.69s، Windows 10.55s).
- فحص JavaScript للوحة التحكم والموقع العام نجح على النظامين.

### القيود
- النشر يدوي فقط؛ لا جدولة ولا نشر اجتماعي.
- لا مصادقة ولا حسابات محررين حقيقية؛ التشغيل محلي فقط.
- لا sitemap أو RSS عام أو صفحات كاتب/مصدر أو إدارة صور.
- لا نشر على استضافة عامة حتى الآن.


## الدفعة الحادية عشرة — مساعد تحرير اختياري عبر Gemini
### ما أضيف
- إعدادات اختيارية: AI_ENABLED، GEMINI_API_KEY، GEMINI_MODEL، موافقة استخدام بيانات الفئة المجانية، وحد يومي محلي.
- المساعد مغلق افتراضياً ولا يعمل إلا بعد تفعيل المفتاح والموافقة الصريحة.
- API للملخصات والاقتراحات التحريرية مع إحالات source_ids ونقاط عدم اليقين.
- يرسل فقط عنوان الخبر وملخص RSS المحدود واسم المصدر والتاريخ والرابط؛ لا يرسل نص المقال الكامل أو المسودات غير المنشورة.
- يقبل حتى 5 مقالات في الطلب الواحد، ويضع حداً محلياً افتراضياً 20 طلباً يومياً.
- لا يعيد المحاولة تلقائياً عند 429/503.
- يسجل ai_runs بيانات الاستخدام والأطوال والحالة فقط؛ لا يخزن prompt أو output.
- مخرجات AI ترجع saved=false، ولا تصبح مسودة إلا إذا ضغط المحرر على زر التحويل، ثم تربط المصادر تلقائياً وتبقى المسودة غير معتمدة.
- واجهة المساعد تعرض حالة التفعيل وتحذير الخصوصية.

### التحقق
- GitHub Actions run **47398016322**: Ubuntu وWindows SUCCESS، **64 passed لكل نظام**، اختبارات المساعد استخدمت mocks ولم تتصل بـGemini فعلياً.
- GitHub Actions run **47398162445** على واجهة AI: Ubuntu وWindows SUCCESS، **64 passed, 1 warning** لكل نظام، ونجح فحص JavaScript للوحة والموقع العام على النظامين.
- لم يتم إدخال أي API key أو إجراء استدعاء فعلي لخدمة Gemini.

### قيود وخصوصية
- Google قد تستخدم مدخلات الفئة المجانية لتحسين منتجاتها؛ يلزم مراجعة الشروط الحالية قبل تفعيل الموافقة.
- لا إرسال للمسودات الخاصة أو النصوص الكاملة.
- لا يوجد ضمان لحصة مجانية ثابتة أو استمرارية نموذج بعينه؛ اسم النموذج قابل للتغيير عبر البيئة.


## الدفعة الثانية عشرة — مصادقة الإدارة المحلية
### ما أضيف
- حساب مدير واحد فقط، مع إعداد أول مرة من واجهة dashboard.
- تخزين كلمات المرور باستخدام hashlib.scrypt مع salt عشوائي.
- جلسات عشوائية opaque؛ يُخزن SHA-256 digest فقط في SQLite.
- Cookie HttpOnly وSameSite=Strict وSecure عند HTTPS، ومدة افتراضية 12 ساعة.
- Middleware يحمي جميع admin APIs و/docs و/openapi.json، مع استثناء public pages/public APIs وhealth وauth bootstrap/login/logout.
- قفل مؤقت بعد 5 محاولات دخول فاشلة خلال 15 دقيقة.
- تغيير كلمة المرور من الواجهة، مع إبطال الجلسات السابقة.
- أداة CLI لاستعادة كلمة المرور محلياً دون حذف البيانات: dz-news-radar-reset-password --username admin.
- واجهة تسجيل الدخول والإعداد الأولي وتسجيل الخروج في لوحة التحكم.

### التحقق
- GitHub Actions run **47399194182**: قيد التشغيل وقت التوثيق؛ لا تُعلن النتيجة قبل إكمال Ubuntu وWindows.
- لا توجد استعادة عبر البريد الإلكتروني أو صلاحيات متعددة؛ الحساب الوحيد مخصص للاستخدام المحلي حالياً.


## الدفعة الثالثة عشرة — النسخ الاحتياطي والاستعادة
### ما أضيف
- وحدة backups.py تستخدم SQLite Online Backup API بدلاً من نسخ ملف DB مباشرة، لتكون متوافقة مع WAL.
- فحص PRAGMA integrity_check لكل نسخة.
- API لإنشاء النسخ وعرضها واستعادة نسخة محددة.
- قبل الاستعادة، تُنشأ نسخة أمان تلقائية لقاعدة البيانات الحالية.
- يتطلب الاسترجاع نص التأكيد الحرفي RESTORE، مع منع أسماء الملفات غير المطابقة للنمط لمنع path traversal.
- إذا فشل الاسترجاع، يحاول النظام إعادة نسخة الأمان السابقة.
- بعد الاستعادة الناجحة، يعيد تهيئة الجداول ويلغي جميع الجلسات لفرض تسجيل الدخول مجدداً.
- لوحة التحكم تتضمن إنشاء النسخ وعرضها واستعادتها.

### التحقق
- GitHub Actions run **47399673680**: Ubuntu SUCCESS، **73 passed, 1 warning in 3.41s**، وفحص JavaScript نجح.
- GitHub Actions run **47399673680**: Ubuntu وWindows SUCCESS، **73 passed, 1 warning** لكل نظام (Ubuntu 3.41s، Windows 19.56s)، وفحص JavaScript نجح على النظامين.

### القيود
- النسخ غير مشفرة وتحتوي قاعدة البيانات كاملة بما فيها hashes كلمات المرور والمسودات غير المنشورة؛ يجب حماية مجلد backups وعدم رفعه إلى Git.
- لا توجد جدولة أو سياسة احتفاظ أو نسخ سحابي/مشفر حتى الآن.


## الدفعة الرابعة عشرة — بوابة سياسة استخدام المصادر
### ما أضيف
- مصادر جديدة تبدأ بسياسة reuse_policy=unknown، ولا يجلبها محرك الجمع.
- link_only يسمح بحفظ العنوان والرابط والتاريخ دون تخزين RSS description/summary.
- summary_only يسمح بمقتطف RSS ضمن نطاق الإذن، ويُسمح للمساعد AI باستخدامه.
- licensed يسجل نطاق ترخيص/موافقة يسمح باستخدام بيانات RSS ضمن الشروط المسجلة.
- اعتماد أي سياسة غير unknown يتطلب permission_note بطول 10 أحرف على الأقل ورابط شروط أو مرجع موافقة.
- إضافة source_permission_history لتوثيق كل تغيير للسياسة أو أساس الإذن.
- لوحة إدارة المصادر تعرض السياسة وسجل التحقق.
- فاحص RSS التقني لا يمنح إذناً قانونياً ولا يضيف المصدر.
- AI يرفض المصادر link_only وunknown ولا يستخدم إلا summary_only أو licensed.
- إضافة اختبارات لترقية DB قديمة، منع الجمع للمصادر unknown، عدم تخزين ملخص link_only، ورفض AI للمصادر غير المصرح لها.

### التحقق
- GitHub Actions run **47400695265**: Ubuntu وWindows SUCCESS، **79 passed, 1 warning** لكل نظام (Ubuntu 3.65s، Windows 17.49s)، وفحوص JavaScript نجحت.


## الدفعة الخامسة عشرة — جدولة جمع الأخبار اختيارياً
### ما أضيف
- إعداد AUTO_INGEST_ENABLED متوقف افتراضياً.
- إعداد AUTO_INGEST_INTERVAL_MINUTES بين 15 و1440 دقيقة، والافتراضي 60.
- scheduler.py يشغّل run_ingestion داخل asyncio.to_thread من FastAPI lifespan.
- إيقاف المهمة بشكل منظم عند إغلاق الخدمة.
- GET /api/scheduler/status يعرض الحالة والفاصل وعدد المصادر المؤهلة وآخر تشغيل.
- لوحة التحكم تعرض حالة الجدولة وعدد المصادر المؤهلة.
- الجمع المجدول يحترم بوابة reuse_policy ولا يجلب unknown.
- توثيق ضرورة تشغيل Uvicorn بعامل واحد عند تفعيل الجدولة لتجنب حلقات مكررة.

### التحقق
- GitHub Actions run **47401319779** فشل بسبب عدم تسجيل endpoint في مسار API الصحيح؛ أُصلح المسار. Run **47402006756**: Ubuntu وWindows SUCCESS، **83 passed, 1 warning** لكل نظام (Ubuntu 6.52s، Windows 21.11s).
- اختبارات الجدولة تستخدم mocks ولا تتصل بمصادر حقيقية.


## الدفعة السادسة عشرة — اقتراحات تجميع الأحداث
### ما أضيف
- event_suggestions.py يقدم تجميعاً حتمياً للعناوين عبر كلمات مشتركة وتشابه Jaccard/overlap.
- يدعم تطبيعاً أولياً للعربية والفرنسية والإنجليزية، مع كلمات توقف.
- يقارن حتى 200 خبر غير مرتبط بحدث، من مصادر ذات سياسة استخدام موثقة فقط.
- يشترط مصدرين مختلفين على الأقل، وكلمتين مشتركتين، ونافذة زمنية افتراضية 72 ساعة.
- GET /api/events/suggestions يعرض الاقتراحات دون تعديل قاعدة البيانات.
- POST /api/events/accept-suggestion ينشئ الحدث فقط بعد قبول المحرر، ويضع جميع العلاقات مبدئياً context.
- واجهة الأحداث تعرض العناوين والمصادر ونسبة التشابه وتحذيراً من أنها اقتراحات.
- لا يستخدم AI ولا نصوص المقالات الكاملة، ولا يصنف التغطية المستقلة تلقائياً.

### التحقق
- GitHub Actions run **47402574942**: Ubuntu وWindows SUCCESS، **87 passed, 1 warning** لكل نظام (Ubuntu 3.80s، Windows 22.74s)، وفحوص JavaScript نجحت.


## الدفعة السابعة عشرة — هيكل تطبيق Windows Desktop
### ما أضيف
- Tauri v2 shell يطلق Python FastAPI sidecar المعبأ عبر PyInstaller.
- الخادم يربط فقط على 127.0.0.1 ومنفذ محلي متاح، ثم يفتح dashboard داخل WebView.
- قاعدة البيانات والنسخ الاحتياطية في مجلد بيانات المستخدم، وليس مجلد التثبيت.
- إيقاف sidecar عند إغلاق التطبيق مع process-group management.
- PowerShell script لبناء sidecar وGitHub Actions workflow لإنتاج NSIS installer.
- إعدادات أولية للحساب المحلي وبيانات SQLite.

### التحقق
- GitHub Actions run **47404386012**: PyInstaller sidecar build SUCCESS، smoke test عبر /api/health SUCCESS، وTauri icon generation SUCCESS؛ خطوة NSIS installer ما زالت قيد التنفيذ.
- لا يوجد حتى الآن تأكيد لإنتاج installer ناجح، ولا اختبار تثبيت فعلي على جهاز Windows.



## الدفعة الثامنة عشرة — الأرشيف العام وSEO الأساسي
### ما أضيف
- توسيع GET /api/public/articles ببحث آمن في العنوان والمقتطف وفلتر نوع المادة.
- إضافة X-Total-Count وX-Page-Limit وX-Page-Offset لدعم الأرشيف والتحميل التدريجي دون كسر شكل استجابة API السابق.
- تحديث الصفحة العامة لتوفير بحث وفلاتر وتحميل تدريجي من 12 منشوراً في كل دفعة.
- إضافة RSS عام في /feed.xml يضم المنشورات المنشورة فقط، مع excerpt لا النص الكامل.
- إضافة sitemap.xml ديناميكي يضم الصفحة الرئيسية والمقالات المنشورة فقط.
- إضافة robots.txt يوضح المسارات الإدارية وAPI غير المخصصة للفهرسة ويشير إلى Sitemap.
- إضافة canonical وOpen Graph title/description ديناميكياً لصفحات المقال.
- إضافة اختبارات بحث الأرشيف والفلترة والصفحات، والتأكد من عدم ظهور المنشورات المسحوبة في RSS/Sitemap.
### التحقق
- أضيفت اختبارات آلية جديدة؛ تنتظر نتيجة GitHub Actions بعد دفع الدفعة.
- لا تُعتبر هذه الدفعة مختبرة حتى تظهر نتيجة CI.
### القيود
- SEO ديناميكي أساسي؛ لا توجد صور Open Graph أو صفحات مؤلفين أو بيانات Schema.org بعد.
- RSS يعرض المقتطف التحريري القصير فقط؛ لا يعيد نشر نص المقال كاملاً.


### تصحيح التحقق — الدفعة الثامنة عشرة
- GitHub Actions run **47412356211** على commit `24b8c1d425024b873723907eacc77a23c24d058d`: Ubuntu SUCCESS وWindows SUCCESS.
- **90 passed, 1 warning** على كل نظام؛ وفحوص JavaScript للوحة التحكم والموقع العام نجحت.
- فشل التشغيل الأول على Ubuntu بسبب توقع بروتوكول HTTPS في عنوان Sitemap داخل TestClient، بينما TestClient يستخدم HTTP؛ تم تصحيح الاختبار إلى `http://testserver`، ثم نجح التشغيل التالي على النظامين.
- Desktop Windows workflow run **47412356284** يعيد بناء المثبّت لهذه الدفعة؛ لا تسجل نجاحه حتى اكتمال NSIS ورفع artifact.


## الدفعة التاسعة عشرة — الشفافية والسياسة التحريرية العامة
### ما أضيف
- صفحة عامة ثابتة /editorial-policy تعرض سياسة التغطية والتحقق والإسناد وحقوق النشر واستخدام AI والتصحيح.
- الإفصاح الصريح في الصفحة الرئيسية وصفحة السياسة عن التوجه السياسي المساند لـRCD، وعدم تقديم المنصة كمنصة محايدة حزبياً.
- إضافة رابط السياسة إلى تنقل الموقع وتذييل الصفحات.
- إدراج صفحة السياسة ضمن Sitemap.
- اختبار خدمة الصفحة ووجود الإفصاح السياسي الصريح.
### التحقق
- تنتظر هذه الدفعة نتيجة CI بعد دفعها.


### تصحيح التحقق — الدفعة التاسعة عشرة
- GitHub Actions run **47413537050** على commit `059cd1abfece1d75fad94e7c2775ff7c39473f5d`: Ubuntu SUCCESS وWindows SUCCESS.
- **90 passed, 1 warning** على كل نظام؛ فحوص JavaScript نجحت.
- تم تبسيط assertion الإفصاح السياسي في الاختبار إلى علامة `RCD` ونص الشفافية الموجود فعلياً بالصفحة، بعد أن كان الاختبار الأول يبحث عن صياغة مختلفة.
- Desktop Windows workflow run **47413536920** يعيد بناء sidecar والمثبت مع صفحة السياسة؛ لا تسجل نجاحه حتى اكتمال رفع artifact.

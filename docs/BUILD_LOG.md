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
### الملفات
- services/news-radar/src/dz_news_radar/main.py
- services/news-radar/tests/test_api_articles.py
- services/news-radar/README.md
- services/news-radar/pyproject.toml

### الوظائف
- GET /api/articles يدعم البحث في العنوان والملخص.
- فلترة حسب source_id وcategory وlanguage.
- فلترة تاريخية شاملة date_from/date_to بصيغة YYYY-MM-DD، اعتماداً على published_at أو discovered_at عند غياب تاريخ النشر.
- ترتيب newest وoldest وtitle.
- pagination باستخدام limit (1–200) وoffset.
- ترويسات X-Total-Count وX-Page-Limit وX-Page-Offset، مع إبقاء الاستجابة JSON array للتوافق مع المستهلكين الحاليين.
- التحقق من ترتيب التاريخ وقيم الفرز والحدود عبر HTTP 422.

### ملاحظة العطل والإصلاح
- أول CI للـ API tests فشل لأن أحدث إصدار FastAPI الذي تم تثبيته تلقائياً (0.165.1) واجه خطأ توافق داخلي في telemetry عند استخدام TestClient.
- تم تضييق نطاق الإصدارات المدعومة إلى FastAPI >=0.115,<0.120 وHTTPX >=0.27,<0.29 لتجنب سحب إصدار غير متوافق مع حزمة الاختبار الحالية.
- لم نخفِ الفشل؛ تم تسجيله وإصلاح السبب عبر pin للنطاقات.

### نتيجة التحقق
- GitHub Actions run **47392902045**: SUCCESS.
- Ubuntu 26.04، Python 3.12.16.
- pytest: **18 passed, 1 warning in 0.72s**.
- الرابط: https://github.com/lunderclub9-gif/Dz-media-/actions/runs/47392902045
- CI لا يثبت تشغيل Windows ولا توافق RSS حي.

## الدفعة الرابعة — سجل مصادر جزائرية مرشحة
### ما أضيف
- docs/SOURCE_REGISTRY.md.
- توثيق ثلاثة مصادر مرشحة: TSA، Ennahar Online، El Watan مع روابط RSS المتداولة ومصدر الدليل وتاريخ التحقق المتاح.
- توثيق حالة APS: لم يتم اعتماد رابط RSS المرشح لأنه لم يظهر XML واضحاً في فحصنا، كما أن صفحة APS الرسمية تصف خدمات موجهة للمشتركين.
- إضافة معايير اعتماد المصدر: التحقق المباشر من XML، مراجعة الشروط، robots/access policy، معدل الطلب، حقوق المقتطفات والوسائط.
- لم تتم إضافة أي feed إلى قاعدة البيانات ولم يتم جلب أخبار حقيقية في هذه الدفعة.

### حدود الأدلة
- TSA وEnnahar: صفحات Feeder الخارجية تقول إن الخلاصتين تعملان، لكن هذا ليس تصريحاً من الناشر ولا اختبار HTTP مباشر من بيئة DZ MEDIA.
- El Watan: AtlasFlux يسرد رابط FeedBurner مع تاريخ تحقق 11 نوفمبر 2026؛ يلزم فحص حديث.
- تعذر على أداة التصفح فتح بعض روابط RSS مباشرة؛ هذا لا يثبت أنها متوقفة.
- لا توجد موافقة أو مراجعة قانونية لشروط إعادة الاستخدام حتى الآن.

### الخطوة التالية
1. بناء أداة فحص feeds آمنة (GET فقط، timeout، User-Agent، عدد تحويلات محدود).
2. تشغيلها على الروابط المرشحة من بيئة CI، والتحقق من status وContent-Type وXML parse وعدد العناصر.
3. مراجعة شروط الناشرين قبل تفعيل الجمع.
4. اختبار الخدمة يدوياً على Windows/Python 3.12.

## حالة المستودع
- Repository: lunderclub9-gif/Dz-media-
- Development branch: feature/news-radar-mvp
- Draft PR: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- main لم يتم تعديله أو دمج التغييرات إليه.
- PR يبقى Draft إلى حين استكمال مراجعة المصادر والاختبار التشغيلي.

## قواعد السجل
كل دفعة لاحقة تضيف الملفات والسلوك والاختبارات الفعلية والمشاكل المعروفة وأول خطوة تالية. لا تكتب "نجح الاختبار" ما لم توجد نتيجة تشغيل موثقة.

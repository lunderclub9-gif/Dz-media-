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

## الدفعة الخامسة — فاحص RSS/Atom آمن (الكود والاختبارات أضيفت؛ CI قيد التحقق)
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
- حجم الاستجابة يتحقق منه بعد أن يحمّل HTTPX الاستجابة في الذاكرة؛ يلزم تحويل النقل إلى streaming قبل اعتباره حداً صارماً للذاكرة.
- الخدمة بلا مصادقة، ويجب أن تبقى محلية ولا تعرض للإنترنت.

## حالة المستودع
- Repository: lunderclub9-gif/Dz-media-
- Development branch: feature/news-radar-mvp
- Draft PR: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- main لم يتم تعديله أو دمج التغييرات إليه.

## قواعد السجل
كل دفعة لاحقة تضيف الملفات والسلوك والاختبارات الفعلية والمشاكل المعروفة وأول خطوة تالية. لا تكتب "نجح الاختبار" ما لم توجد نتيجة تشغيل موثقة.

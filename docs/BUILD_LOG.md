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

## 2026-12-04 — الدفعة الثالثة: البحث والفلاتر والصفحات

### الملفات التي تغيرت
- services/news-radar/src/dz_news_radar/main.py
- services/news-radar/tests/test_api_articles.py (ملف جديد)
- services/news-radar/README.md
- services/news-radar/pyproject.toml

### الوظائف المضافة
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

### نتيجة التحقق الفعلية
- GitHub Actions run **47392902045**: SUCCESS.
- Ubuntu 26.04، Python 3.12.16.
- خطوة pytest: **18 passed, 1 warning in 0.72s**.
- رابط التشغيل: https://github.com/lunderclub9-gif/Dz-media-/actions/runs/47392902045
- CI لا يثبت تشغيل Windows ولا توافق RSS حي.

### ما لم يتم التحقق منه
- لم يتم تشغيل الخدمة يدوياً على Windows للمستخدم.
- لم يتم اختبار RSS من مصادر جزائرية حقيقية.
- لم يتم اعتماد قائمة المصادر النهائية أو تدقيق شروط كل مصدر.
- لا توجد مصادقة؛ الخدمة محلية فقط ويجب عدم كشفها للإنترنت.
- لا يوجد scheduler أو cloud worker أو واجهة Web أو تطبيق Desktop بعد.

### الخطوة التالية
1. تحقق من مصادر RSS الجزائرية الحقيقية وشروط الاستخدام والوصول ومعدلات الطلبات.
2. أضف المصادر الموثقة إلى سجل مصادر مقترح، ولا تضعها كافتراضية قبل التحقق.
3. شغّل الخدمة على Windows/Python 3.12 مع المستخدم.
4. بعد تثبيت جودة المصادر، أضف تصنيفاً أولياً قابلاً للتعديل ثم ابدأ واجهة Control Center.

## حالة المستودع
- Repository: lunderclub9-gif/Dz-media-
- Development branch: feature/news-radar-mvp
- Draft PR: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- main لم يتم تعديله أو دمج التغييرات إليه.
- PR يبقى Draft إلى حين استكمال مراجعة المصادر والاختبار التشغيلي.

## قواعد السجل
كل دفعة لاحقة تضيف الملفات والسلوك والاختبارات الفعلية والمشاكل المعروفة وأول خطوة تالية. لا تكتب "نجح الاختبار" ما لم توجد نتيجة تشغيل موثقة.

# DZ MEDIA — تعليمات تسليم العمل للوكيل التالي

اقرأ هذا الملف قبل تعديل المستودع حتى تستطيع متابعة المشروع دون الاعتماد على محادثة سابقة.

## المستودع والفروع
- Repository: lunderclub9-gif/Dz-media-
- Stable baseline: main
- Current development branch: feature/news-radar-mvp
- Draft Pull Request: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- آخر تحقق برمجي موثق: GitHub Actions run 47392902045.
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

## الحالة التقنية
خدمة FastAPI + SQLite في services/news-radar.

الموجود:
- إدارة مصادر RSS/Atom وتفعيلها وتعطيلها.
- جلب يدوي عبر POST /api/ingestion/run.
- حفظ المقالات ومنع تكرار canonical URLs.
- سجل تشغيل وأخطاء.
- API للصحة والمصادر والمقالات والتشغيل وسجل التشغيل.
- GET /api/articles يدعم q وsource_id وcategory وlanguage وdate_from وdate_to وsort وlimit وoffset.
- ترويسات pagination: X-Total-Count وX-Page-Limit وX-Page-Offset.
- الاستجابة ما زالت JSON array لتوافق النسخة السابقة.
- اختبارات صمود RSS/Atom واختبارات API للبحث والفلاتر والترتيب والصفحات.
- نطاق التبعيات مثبت: FastAPI >=0.115,<0.120 وHTTPX >=0.27,<0.29؛ لا توسع هذه الحدود دون تشغيل CI.
- سجل المصادر المرشحة في docs/SOURCE_REGISTRY.md. لا توجد مصادر معتمدة أو مفعلة افتراضياً حتى الآن.

## آخر تحقق فعلي
GitHub Actions run **47392902045**:
- Ubuntu 26.04
- Python 3.12.16
- pytest: **18 passed, 1 warning in 0.72s**
- الرابط: https://github.com/lunderclub9-gif/Dz-media-/actions/runs/47392902045

تنبيه: سبق أن فشل CI run 47392817532 بسبب توافق FastAPI 0.165.1 مع telemetry عند استخدام TestClient. تم إصلاح ذلك بتثبيت نطاق FastAPI وHTTPX، ثم نجح run 47392902045. لا تتجاهل هذه المعلومة عند تحديث التبعيات.

هذه نتيجة CI آلية وليست اختبار Windows أو اختبار مصادر جزائرية حقيقية.

## أول مهمة للوكيل التالي
بناء أداة فحص feeds آمنة، ثم التحقق من المصادر المرشحة:
- TSA: https://www.tsa-algerie.com/feed/
- Ennahar Online: https://www.ennaharonline.com/feed/
- El Watan: https://feeds.feedburner.com/elwatan/4pwdGeU2mTa

يجب أن تتحقق الأداة من status وContent-Type وXML/Atom parsing وعدد العناصر مع timeout وUser-Agent وحد تحويلات. لا تجمع المقالات ولا تضف المصادر لقاعدة البيانات خلال خطوة الفحص.
بعد الفحص:
- راجع شروط الناشر وحقوق إعادة الاستخدام ومعدل الطلب.
- لا تعتبر الدليل الخارجي ترخيصاً.
- لا تضف APS حتى يتوفر endpoint رسمي صالح أو موافقة واضحة؛ راجع SOURCE_REGISTRY.md.

## بعد ذلك
1. شغّل الخدمة على Windows/Python 3.12.
2. اختبر /api/health و/docs وإضافة مصدر وجمعه بعد الاعتماد.
3. أضف تصنيفاً أولياً قابلاً للتعديل.
4. ابدأ واجهة Web RTL خفيفة بعد استقرار API والمصادر.
5. Event Intelligence ثم Editorial Workspace ثم Website Manager.
6. تطبيق Windows عبر Tauri بعد استقرار الواجهة.
7. Social Publisher عبر واجهات رسمية فقط.
8. Cloud worker بعد المصادقة وإدارة الأسرار وحدود الاستضافة.

## أسلوب العمل
- تغييرات صغيرة واختبارات لكل منطق جديد.
- لا تدّع نجاح اختبار لم يتم تشغيله.
- بعد كل دفعة حدّث BUILD_LOG.md وROADMAP.md وAGENT_HANDOFF.md.
- اترك main مستقراً، واستخدم Pull Request للمراجعة.

# DZ MEDIA — تعليمات تسليم العمل للوكيل التالي

اقرأ هذا الملف قبل تعديل المستودع.

## المستودع والفروع
- Repository: lunderclub9-gif/Dz-media-
- Stable baseline: main
- Current development branch: feature/news-radar-mvp
- لا تدمج إلى main دون اختبارات ومراجعة صريحة.
- لا تحذف أو تعِد كتابة ملفات الوثائق الحالية بلا سبب.

## اقرأ بالترتيب
1. README.md
2. docs/MASTER_PLAN.md
3. docs/ARCHITECTURE.md
4. docs/EDITORIAL_POLICY.md
5. docs/ROADMAP.md
6. docs/DATA_MODEL.md
7. docs/BUILD_LOG.md
8. services/news-radar/README.md

## القرارات الثابتة
- Hybrid، ميزانية صفرية قدر الإمكان، Web + Windows Desktop.
- تغطية جميع الجزائر دون تفضيل جغرافي.
- الهوية السياسية المعلنة والسياسة التحريرية موثقتان في EDITORIAL_POLICY.md.
- بناء محرك الأخبار قبل الموقع.
- عدم نشر الأخبار تلقائياً في MVP.
- كل خبر يجب أن يحتفظ بالمصدر والرابط والتواريخ.
- لا أسرار أو مفاتيح API في Git.
- الخدمة الحالية محلية فقط ولا تحتوي مصادقة؛ لا تعرضها للإنترنت.

## ما تم بناؤه
انظر docs/BUILD_LOG.md للحصول على سجل مؤرخ. باختصار: أول خدمة FastAPI مع SQLite، إدارة RSS sources، ingestion يدوي، تخزين articles، منع تكرار canonical URLs، وسجل تشغيل.

## ما يجب على الوكيل التالي فعله أولاً
1. فحص git status والفرع الحالي وسجل commits.
2. تثبيت Python 3.12 وإنشاء venv وفق تعليمات الخدمة.
3. تشغيل pytest وتسجيل النتائج الفعلية في BUILD_LOG.md.
4. تشغيل uvicorn والتحقق من /api/health و/docs.
5. اختبار إضافة RSS تجريبي عام مسموح ثم تشغيل /api/ingestion/run.
6. إصلاح أي فشل قبل إضافة ميزات جديدة.

## بعد نجاح الاختبار
- إضافة اختبارات تكامل باستخدام HTTP mocking دون الاعتماد على RSS حي في CI.
- تحسين التعامل مع روابط إعادة التوجيه وAtom وحقول feed غير القياسية.
- إضافة pagination للأخبار.
- إضافة تصنيف أولي واختباراته.
- إضافة مصدر/موصل RSS حقيقي بعد التحقق من سياسة المصدر.
- لا تبدأ Cloud deployment أو نشر الموقع قبل وضع المصادقة وإدارة الأسرار وحدود الخدمة.

## أسلوب العمل
- تغييرات صغيرة ومراجعة كل مرحلة.
- اختبارات لكل منطق جديد.
- تحديث BUILD_LOG.md وROADMAP.md وAGENT_HANDOFF.md بعد كل دفعة.
- عدم الادعاء بأن اختباراً نجح ما لم يتم تشغيله فعلياً.

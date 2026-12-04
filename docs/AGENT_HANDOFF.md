# DZ MEDIA — تعليمات تسليم العمل للوكيل التالي

اقرأ هذا الملف قبل تعديل المستودع. الغرض أن يستطيع وكيل جديد متابعة العمل دون الاعتماد على محادثة سابقة.

## المستودع والفروع
- Repository: lunderclub9-gif/Dz-media-
- Stable baseline: main
- Current development branch: feature/news-radar-mvp
- Draft Pull Request: https://github.com/lunderclub9-gif/Dz-media-/pull/1
- آخر commit معروف في دفعة اختبارات الصمود: 507f99973cc24ca484e3b429a8ff09b77ddef291.
- لا تدمج إلى main دون اختبارات ومراجعة صريحة.
- لا تحذف أو تعِد كتابة الوثائق القائمة بلا سبب.
- لا تفترض أن الكود اجتاز الاختبارات لمجرد وجود ملفات الاختبار.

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
- التشغيل Hybrid، والميزانية 0 DZD قدر الإمكان، والواجهات Web + Windows Desktop.
- التغطية لجميع الجزائر دون تفضيل جغرافي.
- الهوية السياسية المعلنة والسياسة التحريرية موثقتان في EDITORIAL_POLICY.md.
- بناء محرك الأخبار قبل الموقع.
- لا نشر آلي في MVP؛ كل مادة تحتاج مراجعة بشرية.
- كل خبر يحتفظ بالمصدر والرابط والتواريخ.
- لا أسرار أو مفاتيح API في Git.
- الخدمة الحالية محلية فقط ولا تحتوي مصادقة؛ لا تعرضها للإنترنت.

## الحالة التقنية الحالية
فرع العمل: feature/news-radar-mvp

تم إنشاء خدمة FastAPI + SQLite في services/news-radar، وتشمل:
- تسجيل مصادر RSS وإدارتها وتفعيلها/تعطيلها.
- جلب RSS/Atom يدوياً عبر POST /api/ingestion/run.
- تخزين المقالات ومنع تكرار canonical URLs.
- endpoints للصحة والمصادر والمقالات وسجل التشغيل.
- اختبارات unit/integration أولية.
- GitHub Actions workflow لتشغيل pytest.
- الملف tests/test_ingestion_resilience.py يغطي Atom، وHTTP 503، وXML التالف، وفشل الاتصال الشبكي باستخدام mocks.

**آخر تحقق فعلي:** GitHub Actions run 47392372359 نجح على Ubuntu 26.04 وPython 3.12.16؛ pytest أظهر 9 passed in 0.19s.
رابط التشغيل: https://github.com/lunderclub9-gif/Dz-media-/actions/runs/47392372359
هذه نتيجة CI آلية وليست اختبار Windows أو اختبار مصدر إخباري حي.
راجع docs/BUILD_LOG.md للتفاصيل الدقيقة.

## أول مهمة للوكيل التالي
1. تحقق من آخر commit وحالة PR ونتيجة Actions على الفرع.
2. أضف pagination وترتيباً وفلاتر للأخبار مع اختبارات.
3. تحقق من صحة الاستعلامات وحدود الصفحة والترتيب، ولا تكسر واجهة API الحالية.
4. بعد ذلك اختبر مصادر جزائرية حقيقية مسموحاً بها، وسجل شروط الاستخدام ومعدل الطلبات.

## بعد الاختبارات
- تشغيل الخدمة على Windows/Python 3.12 وفق services/news-radar/README.md.
- التحقق من /api/health و/docs، ثم إضافة RSS تجريبي مسموح وتشغيل ingestion.
- إضافة تصنيف أولي قابل للتعديل.
- اعتماد مجموعة مصادر جزائرية بعد التحقق من RSS وشروط الاستخدام لكل مصدر.
- إضافة واجهة Web بعد استقرار API.
- لا تبدأ Cloud deployment قبل المصادقة وإدارة الأسرار وحدود الاستضافة.

## أسلوب العمل
- تغييرات صغيرة واختبارات لكل منطق جديد.
- لا تدّع نجاح اختبار لم يتم تشغيله.
- بعد كل دفعة حدّث BUILD_LOG.md وROADMAP.md وAGENT_HANDOFF.md.
- اترك main مستقراً، واستخدم Pull Request للمراجعة.

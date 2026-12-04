# DZ MEDIA — تعليمات تسليم العمل للوكيل التالي

اقرأ هذا الملف قبل تعديل المستودع. الغرض أن يستطيع وكيل جديد متابعة العمل دون الاعتماد على محادثة سابقة.

## المستودع والفروع
- Repository: lunderclub9-gif/Dz-media-
- Stable baseline: main
- Current development branch: feature/news-radar-mvp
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

راجع docs/BUILD_LOG.md لمعرفة ما نُفذ وما لم يتم التحقق منه. لم يثبت بعد نجاح الاختبارات أو الاتصال بمصادر حقيقية.

## أول مهمة إلزامية للوكيل التالي
1. تحقق من الفرع الحالي وآخر commits وحالة المستودع.
2. تحقق من نتيجة GitHub Actions للفرع feature/news-radar-mvp.
3. إذا لم تتوفر نتيجة CI، شغّل Python 3.12 محلياً:
   - cd services/news-radar
   - py -3.12 -m venv .venv
   - .\.venv\Scripts\Activate.ps1
   - python -m pip install --upgrade pip
   - pip install -e ".[dev]"
   - pytest -q
4. شغّل uvicorn dz_news_radar.main:app --reload.
5. تحقق من /api/health و/docs، ثم أضف RSS تجريبياً مسموحاً وشغّل ingestion.
6. سجل النتائج الحقيقية في docs/BUILD_LOG.md، وأصلح الفشل قبل توسيع الميزات.

## بعد التحقق الناجح
- إضافة اختبارات لفشل الشبكة وHTTP status غير الناجح وfeed تالف.
- مراجعة التعامل مع Atom وحقول التاريخ وروابط إعادة التوجيه.
- إضافة pagination وترتيب/فلاتر أفضل للأخبار.
- إضافة تصنيف أولي واختباراته.
- اعتماد مجموعة مصادر جزائرية بعد التحقق من RSS وشروط الاستخدام لكل مصدر.
- إضافة واجهة Web بعد استقرار API.
- لا تبدأ Cloud deployment قبل المصادقة وإدارة الأسرار وحدود الاستضافة.

## أسلوب العمل
- تغييرات صغيرة واختبارات لكل منطق جديد.
- لا تدّع نجاح اختبار لم يتم تشغيله.
- بعد كل دفعة حدّث BUILD_LOG.md وROADMAP.md وAGENT_HANDOFF.md.
- اترك main مستقراً، واستخدم Pull Request للمراجعة.

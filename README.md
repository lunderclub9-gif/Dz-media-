# DZ MEDIA

**منصة إعلامية جزائرية ذكية لإدارة الأخبار والمحتوى والموقع**

DZ MEDIA مشروع طويل الأمد لبناء نظام يجمع الأخبار الجزائرية من مصادر متعددة، ينظمها ويقارنها، ويساعد على إنتاج محتوى عربي أصلي، ثم يدير الموقع الإلكتروني والنشر الرقمي ضمن صلاحيات واضحة.

## القرارات المعتمدة

- **التشغيل:** Hybrid — خدمات جمع ومعالجة مجدولة على الإنترنت، ولوحة تحكم محلية/ويب.
- **الميزانية:** 0 DZD قدر الإمكان؛ لا توجد خدمة مدفوعة إلزامية في التصميم.
- **الواجهات:** Web + Windows Desktop.
- **التغطية:** كامل الجزائر، دون تفضيل جغرافي.
- **لغة الواجهة والمحتوى الأساسي:** العربية مع دعم مصادر عربية وفرنسية، وإضافة الأمازيغية تدريجياً.
- **النشر:** يبدأ بمراجعة بشرية إلزامية؛ لا يُفعّل النشر المستقل إلا لاحقاً وبقواعد وصلاحيات واختبارات.

## المبدأ

نبدأ بمحرك الأخبار قبل الموقع. كل خبر ومسودة ومقال منشور يجب أن يكون قابلاً للتتبع إلى مصادره الأصلية، مع فصل الوقائع عن الرأي والتحليل والموقف الحزبي.

## الوثائق

- [الخطة الرئيسية](docs/MASTER_PLAN.md)
- [المعمارية التقنية](docs/ARCHITECTURE.md)
- [خارطة الطريق](docs/ROADMAP.md)
- [السياسة التحريرية](docs/EDITORIAL_POLICY.md)
- [نموذج البيانات الأولي](docs/DATA_MODEL.md)
- [سجل الإنجاز](docs/BUILD_LOG.md)
- [تعليمات تسليم العمل للوكيل التالي](docs/AGENT_HANDOFF.md)

## الكود الحالي

- [News Radar service](services/news-radar/)
- [تعليمات تشغيل الخدمة ولوحة التحكم](services/news-radar/README.md)
- [GitHub Actions tests](.github/workflows/news-radar-tests.yml)

## الحالة الحالية

نسخة News Radar الأولية موجودة على فرع `feature/news-radar-mvp`. تشمل FastAPI وSQLite، جمعاً يدوياً، فلاتر الأخبار، فاحص RSS/Atom محدوداً، سجلاً للفحوصات، 12 تصنيفاً عربياً قابلاً للتعديل، ولوحة تحكم عربية RTL محلية تشمل الأحداث والتحرير والمراجعة، مع موقع عام يعرض المقالات المعتمدة المنشورة يدوياً فقط، ومساعد Gemini اختياري مع موافقة خصوصية صريحة، ومصادقة محلية بحساب مدير واحد، ونسخ احتياطي واستعادة SQLite، وبوابة حقوق استخدام المصادر، وجدولة جمع اختيارية متوقفة افتراضياً، واقتراحات تجميع أحداث تتطلب موافقة المحرر. افتح `/dashboard` بعد تشغيل الخدمة. آخر CI للجدولة وبوابة المصادر: Ubuntu وWindows نجحا بـ83 اختباراً لكل نظام، وفحوص JavaScript نجحت.

**تنبيه:** الخدمة الحالية محلية فقط ولا تحتوي مصادقة؛ لا تنشرها على الإنترنت في هذه المرحلة.


## Windows Desktop
A Tauri v2 wrapper and PyInstaller Python sidecar are now scaffolded under `desktop/`. The sidecar binds only to loopback and stores SQLite in the per-user app-data directory. The Windows installer workflow is being validated; do not treat the installer as released until the workflow succeeds and a real Windows smoke test is completed. See [desktop/README.md](desktop/README.md).

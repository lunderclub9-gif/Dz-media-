# DZ MEDIA — نموذج البيانات الأولي

هذا نموذج منطقي مبدئي. لا تُنشأ migrations قبل مراجعة العلاقات والقيود والاحتياجات الفعلية للمرحلة الأولى.

## الكيانات

### sources
- id
- name
- homepage_url
- language
- country
- source_type
- active
- editorial_notes
- created_at / updated_at

### source_feeds
- id
- source_id
- feed_url
- feed_type
- polling_interval
- last_checked_at
- last_success_at
- last_error
- active

### articles
يمثل مادة المصدر المكتشفة، وليس المقال الذي ستنشره المنصة.
- id
- source_id
- external_id
- canonical_url
- title
- excerpt
- published_at
- discovered_at
- language
- content_hash
- raw_metadata_json
- status
- category_id (اختياري، FK إلى categories)

قيود مهمة:
- unique على canonical_url عند توفره.
- unique مركب مناسب لـ source_id + external_id عند توفر external_id.
- لا تعتمد إزالة التكرار على العنوان وحده.

### feed_checks
- id
- checked_at
- url / final_url
- status_code / content_type / feed_type
- channel title / feed link
- item_count / latest_published_at
- ok / reason

يسجل فحص الخلاصة metadata ونتيجته فقط، ولا يخزن عناوين المقالات أو ملخصاتها أو نصوصها.

### news_events
- id
- title
- summary
- first_seen_at
- last_seen_at
- status
- created_at / updated_at

### event_articles
- event_id
- article_id
- relation_type: independent / syndicated / official_statement / context
- match_reason
- added_at

في MVP، ربط الخبر بالحدث قرار تحريري يدوي. يُحسب عدد المصادر المستقلة فقط من الروابط التي صنفها المحرر صراحةً على أنها independent، مع احتساب المصدر مرة واحدة مهما تعددت مقالاته. لا توجد مطابقة أحداث آلية بعد.

### categories
- id
- name (Arabic display name)
- slug (stable URL/API key)
- description
- is_active
- created_at / updated_at

في News Radar MVP، يحتوي كل مقال مصدر على category_id اختياري واحد. التصنيف يدوي وقابل للتعديل؛ لا يدّعي النظام تصنيفاً آلياً في هذه المرحلة. يمكن لاحقاً إضافة tags متعددة مستقلة عن التصنيف الأساسي.

### entities
- id
- entity_type
- canonical_name
- alternate_names_json

### article_entities
- article_id
- entity_id
- mention_context

### editorial_drafts
- id
- event_id اختياري
- title
- body
- content_type
- language
- status (draft / needs_review / needs_changes / approved / rejected)
- created_at / updated_at

### draft_sources
- draft_id
- article_id
- usage_note
- added_at

### editorial_reviews
- id
- draft_id
- reviewer_name
- decision
- notes
- reviewed_at

### editorial_draft_revisions
- id
- draft_id
- title
- body
- content_type
- language
- status
- saved_at

### published_posts
- id
- draft_id (unique FK)
- slug (unique)
- title / excerpt / body snapshot
- content_type / language
- status (published / unpublished)
- published_at
- created_at / updated_at

### Backup files
- SQLite snapshot files named `dz-media-YYYYMMDD-HHMMSS-xxxxxxxx.sqlite3` stored in a local backups directory.
- No backup metadata table; the file itself is checked with `PRAGMA integrity_check`.

### ai_runs
- id
- task
- model
- status / http_status
- article_count
- input_chars / output_chars
- error_code
- created_at

لا تُحفظ نصوص prompts أو model outputs في سجل الاستخدام.

### publication_logs
- id
- published_post_id
- action (published / unpublished / republished)
- status
- details_json
- created_at

تُحفظ نسخة النص السابق قبل كل تعديل على المسودة القابلة للتحرير.

### published_posts
- id
- draft_id
- website_post_id
- canonical_url
- published_at
- publication_status

### publication_logs
- id
- target
- content_id
- action
- status
- error_message
- created_at

### media_assets
- id
- file_path_or_url
- source_url
- license
- attribution
- media_type
- created_at

### jobs
- id
- job_type
- status
- started_at
- finished_at
- checkpoint_json
- error_message

### audit_logs
- id
- actor_id
- action
- target_type
- target_id
- details_json
- created_at

### users / roles / permissions
تُستخدم لإدارة الوصول، حتى لو بدأت النسخة الأولى بمسؤول واحد.

### backup_records / monitoring_events
لتوثيق النسخ الاحتياطية وحالة الخدمات والأعطال.

## مبادئ البيانات

1. فصل مادة المصدر عن المسودة التحريرية والمقال المنشور.
2. حفظ مصدر كل معلومة وروابطها.
3. عدم الكتابة فوق بيانات المصدر الأصلية عند تحديث المسودة.
4. حفظ تاريخ التعديلات.
5. استخدام UTC للتخزين وتحويل الوقت للواجهة حسب المنطقة.
6. عدم تخزين أسرار الحسابات أو مفاتيح API كنص صريح.
7. تصميم حذف/أرشفة يحافظ على سجل التدقيق.

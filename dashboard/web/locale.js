'use strict';
// Translate interface prose, never raw research reports, identifiers or JSON.
(() => {
  const copy = [
    ['ARSM · Research overview','ARSM · نظرة عامة على البحث'],
    ['ARSM · Attack comparison','ARSM · مقارنة الهجمات'],
    ['Input sanitizer summary','ملخّص مُعقّم المدخلات'],
    ['Standalone adversarial detector: seen vs unseen attacks','كاشف adversarial attacks المستقل: هجمات مرئية وغير مرئية'],
    ['Sanitizer-aware adaptive attack (BPDA-PGD-10, ε=0.10)','هجوم تكيّفي واعٍ بالمُعقّم (BPDA-PGD-10، ε=0.10)'],
    ['An adversarial alert does not prove malware.','تنبيه الهجوم العدائي لا يُثبت أن الملف برمجية ضارة.'],
    ['Alert ≠ Malware','التنبيه ≠ برمجية ضارة'],
    ['Sprint 11 report','تقرير Sprint 11'],
    ['Sprint 12 report','تقرير Sprint 12'],
    ['Sprint 13 report','تقرير Sprint 13'],
    ['Comparison Report v1 (M4)','تقرير المقارنة v1 (M4)'],
    ['Check adversarial detector','فحص كاشف الهجمات العدائية'],
    ['Standalone adversarial detector (/detect)','كاشف الهجمات العدائية المستقل (/detect)'],
    ['Preprocessing SHA-256','تجزئة المعالجة المسبقة SHA-256'],
    ['Feature schema SHA-256','تجزئة مخطط الخصائص SHA-256'],
    ['Saved batch history and exports','سجل الدفعات المحفوظة والتصدير'],
    ['Filter by model version','تصفية حسب إصدار النموذج'],
    ['Filter by detector flag','تصفية حسب تنبيه الكاشف'],
    ['All detector states','جميع حالات الكاشف'],
    ['Flagged (alert)','منبَّه (إنذار)'],
    ['Not flagged','غير منبَّه'],
    ['Rows per page','عدد الصفوف لكل صفحة'],
    ['Default (100)','الافتراضي (100)'],
    ['Export history PDF','تصدير السجل بصيغة PDF'],
    ['Previous page','الصفحة السابقة'],
    ['Next page','الصفحة التالية'],
    ['Measured CPU inference latency and TorchScript export','زمن الاستدلال المقاس على المعالج وتصدير TorchScript'],
    ['Latency benchmark artifact is unavailable.','ملف قياس زمن الاستدلال غير متاح.'],
    ['Preparing PDF export…','جارٍ تجهيز تصدير PDF…'],
    ['History PDF export is ready.','تصدير السجل بصيغة PDF جاهز.'],
    ['Checking adversarial detector…','جارٍ فحص كاشف الهجمات العدائية…'],
    ['Enter valid 64-character lowercase SHA-256 preprocessing and schema IDs.','أدخل معرّفات SHA-256 صالحة مكوّنة من 64 حرفًا سداسيًا عشريًا صغيرًا للمعالجة المسبقة والمخطط.'],
    ['Integrated defense pipeline','مسار الدفاع المتكامل'],
    ['Adaptive attacks (fresh + BPDA + CW-L2)','هجمات تكيّفية (مباشرة + BPDA + CW-L2)'],
    ['Non-adaptive replay (baseline crafted)','إعادة تشغيل غير تكيّفية (مصمّمة على النموذج الأساسي)'],
    ['Research overview and a recorded adversarial feature-space experiment.','نظرة عامة على البحث وتجربة مسجّلة لهجوم في feature space.'],
    ['Recorded exploratory attack results, comparison conditions and research limitations.','نتائج هجمات استكشافية مسجّلة، وشروط المقارنة، وحدود البحث.'],
    ['Historical model validation, dataset provenance, methods and gated feature prediction.','نتائج التحقق التاريخية للنماذج، ومصدر البيانات، والمنهجية، والتنبؤ المشروط بالخصائص.'],
    ['Threat assumptions, transfer evidence and feature-space realism limitations.','افتراضات التهديد، وأدلة transfer، وحدود الواقعية في feature space.'],
    ['Research overview','نظرة عامة على البحث'],
    ['Research project','المشروع البحثي'],
    ['On this page','في هذه الصفحة'],
    ['ARSM / Research overview','ARSM / نظرة عامة على البحث'],
    ['Research status','حالة البحث'],
    ['Exploratory, feature-space only · Real transfer pending · Frozen benchmark not yet accepted · Defenses planned','استكشافي ضمن feature space فقط · transfer: القياس الفعلي قيد الانتظار · frozen benchmark: لم يُعتمد بعد · الدفاعات مخطَّط لها'],
    ['Research flow','سير البحث'],
    ['From public EMBER feature records to planned defenses: each stage shows whether evidence is measured, pending or planned.','من سجلات خصائص EMBER العامة إلى الدفاعات المخطَّطة: توضّح كل مرحلة ما إذا كانت الأدلة مقاسة أو قيد الانتظار أو مخطَّطة.'],
    ['Research workflow from EMBER features to planned defenses','تسلسل البحث من خصائص EMBER إلى الدفاعات المخطَّطة'],
    ['Measured · dataset','مقاس · مجموعة بيانات'],
    ['2,381 numeric features extracted from labeled Windows programs; files are not executed.','2,381 خاصية رقمية مستخرجة من برامج Windows المصنّفة؛ ولا تُشغّل الملفات.'],
    ['Detectors','الكواشف'],
    ['Measured · validation','مقاس · تحقق'],
    ['Classical models and TabularMLP classifiers are trained on feature records and scored on held-out rows.','تُدرَّب النماذج التقليدية ومصنّفات TabularMLP على سجلات الخصائص وتُقيَّم على صفوف محتجزة.'],
    ['Feature-space attacks','هجمات feature space'],
    ['Measured · exploratory','مقاس · استكشافي'],
    ['FGSM, PGD and CW-L2 modify allowed numeric features to measure induced errors.','تعدّل FGSM و PGD و CW-L2 الخصائص الرقمية المسموح بها لقياس الأخطاء المستحدثة.'],
    ['Transfer and realism','transfer والواقعية'],
    ['Real black-box transfer and executable realizability are not yet measured or established.','لم يُقس transfer الحقيقي في black-box بعد، ولم تُثبت إمكانية تحقيقه في ملف تنفيذي.'],
    ['Planned defenses','الدفاعات المخطَّطة'],
    ['Planned','مخطَّطة'],
    ['Hardened models and comparative defense evaluations will be recorded in later sprints.','ستُسجَّل النماذج المعزَّزة ومقارنات تقييم الدفاعات في مراحل لاحقة.'],
    ['The flow shows research scope, not a deployed antivirus pipeline: feature-space changes do not establish a valid executable modification.','يعرض التسلسل نطاق البحث لا نظام مكافحة فيروسات منشورًا: لا تُثبت تعديلات feature space صلاحية تعديل ملف تنفيذي.'],
    ['Adversarial resilience in malware detection','متانة كشف البرمجيات الضارة أمام adversarial attacks'],
    ["This project studies machine-learning malware detectors using numeric features extracted from files. Adversarial examples are deliberately modified inputs used to test whether a model's decision changes. The recorded experiments evaluate these changes in feature space, not on executable files.",'يدرس المشروع كواشف البرمجيات الضارة القائمة على التعلّم الآلي باستخدام خصائص رقمية مستخرجة من الملفات. وتُعدّ adversarial examples مدخلات تُعدّل عمدًا لاختبار تغيّر قرار النموذج. تُقيّم التجارب المسجّلة هذه التعديلات في feature space، لا على ملفات تنفيذية.'],
    ['Research method','منهجية البحث'],
    ['Train a detector','تدريب كاشف'],
    ['Learn from feature records with known benign or malicious labels.','يتعلّم الكاشف من سجلات خصائص ذات تصنيفات مرجعية معروفة، ضارة أو غير ضارة.'],
    ['Test model decisions','اختبار قرارات النموذج'],
    ['Measure whether allowed feature changes turn correct decisions into errors.','نقيس ما إذا كانت التعديلات المسموح بها للخصائص تحوّل القرارات الصحيحة إلى أخطاء.'],
    ['Evaluate defenses','تقييم الدفاعات'],
    ['Defense methods and comparative evaluations are planned; results are not yet available.','تُخطّط وسائل الدفاع والتقييمات المقارنة لمرحلة لاحقة؛ ولا تتوافر نتائجها بعد.'],
    ['Recorded case study','دراسة حالة مسجّلة'],
    ['Phase 1 demonstration','عرض المرحلة الأولى'],
    ['Phase 1 performance report','تقرير أداء المرحلة الأولى'],
    ['Review the EMBER dataset and baseline, replay two recorded cases, then compare the cohort results. Feature uploads and history are on Models and data.','راجع بيانات EMBER والنموذج الأساسي، وأعد عرض حالتين مسجّلتين، ثم قارن نتائج مجموعة التقييم. رفع الخصائص والسجل في صفحة النماذج والبيانات.'],
    ['Loading the recorded Phase 1 snapshot…','جارٍ تحميل نتائج المرحلة الأولى المسجّلة…'],
    ['The recorded Phase 1 snapshot is unavailable.','نتائج المرحلة الأولى المسجّلة غير متاحة.'],
    ['Fixed demonstration cohort: 128 operating-validation rows (seed 42).','مجموعة العرض الثابتة: 128 عينة من تقسيم التحقق التشغيلي (البذرة 42).'],
    ['Replay: decision changed','أعد العرض: تغيّر القرار'],
    ['Replay: decision stayed correct','أعد العرض: ظل القرار صحيحًا'],
    ['Export Phase 1 cohort CSV','تصدير نتائج مجموعة المرحلة الأولى بصيغة CSV'],
    ['Recorded case catalogue','فهرس الحالات المسجّلة'],
    ['Browse cases in the selected experiment. The link identifies the recorded run, configuration and sample.','تصفّح حالات التجربة المختارة. الرابط يحدّد التشغيل والإعدادات والعينة المسجّلة.'],
    ['Filter by method, norm, seed, outcome, or row','تصفية حسب الطريقة أو المعيار أو البذرة أو النتيجة أو رقم الصف'],
    ['Export matching cases as CSV','تصدير الحالات المطابقة بصيغة CSV'],
    ['Or select a JSON file of numeric feature rows','أو اختر ملف JSON يحتوي على صفوف خصائص رقمية'],
    ['A successful file submission records the batch results locally. Clear the file selection to classify pasted rows.','عند نجاح إرسال الملف، تُحفظ نتائج الدفعة محليًا. ألغِ اختيار الملف لتصنيف الصفوف الملصقة.'],
    ['Load batch history','عرض سجل الدفعات'],
    ['Export history CSV','تصدير السجل بصيغة CSV'],
    ['matching recorded cases','حالة مسجّلة مطابقة'],
    ['The linked case is unavailable. Choose another recorded case from the catalogue.','الحالة المرتبطة غير متاحة. اختار حالة مسجّلة أخرى من الفهرس.'],
    ['A three-step replay shows the original classification, a feature change, and the resulting decision. No experiment is executed in the browser.','يعرض شرح من ثلاث خطوات التصنيف الأصلي، وتعديل الخصائص، والقرار الناتج. ولا تُشغّل تجربة في المتصفح.'],
    ['View the recorded case','استعراض الحالة المسجّلة'],
    ['Dataset and interpretation','البيانات وتفسير النتائج'],
    ['EMBER feature records','سجلات خصائص EMBER'],
    ['EMBER contains numeric descriptions extracted from Windows programs, with known labels where available. Each sample is one feature record; the original program is not executed.','تضم EMBER أوصافًا رقمية مستخرجة من برامج Windows، مع التصنيفات المرجعية حيث تتوافر. تمثّل كل عينة سجل خصائص واحدًا؛ ولا يُشغّل البرنامج الأصلي.'],
    ['Research use and scope','استخدام البحث ونطاقه'],
    ['These tests help researchers assess detector decisions under specified conditions. The prototype is not a complete antivirus product.','تساعد الاختبارات الباحثين في تقييم قرارات الكاشف ضمن شروط محدّدة. والنموذج البحثي ليس منتجًا متكاملًا لمكافحة الفيروسات.'],
    ['Limits of an individual case','حدود الحالة الفردية'],
    ['A selected case illustrates one outcome. Aggregate results describe the evaluated cohort under the specified model, sample selection and constraints; neither establishes a valid executable modification.','توضّح الحالة المختارة نتيجة واحدة. وتصف النتائج المجمّعة cohort وفق النموذج والعينات والقيود المحدّدة؛ ولا تثبت أيٌّ منهما صلاحية تعديل ملف تنفيذي.'],
    ['Evaluation objective','هدف التقييم'],
    ['Clean accuracy alone does not establish robustness. This study measures attack-induced errors; future work will evaluate defenses and their effect on ordinary performance.','لا تثبت الدقة قبل الهجوم وحدها متانة النموذج. تقيس الدراسة الأخطاء التي أحدثتها الهجمات؛ وسيقيّم العمل المستقبلي الدفاعات وأثرها على الأداء في الظروف العادية.'],
    ['View attack results and methodology','استعراض نتائج الهجمات والمنهجية'],
    ['Recorded model decisions before and after feature-space attacks, with the conditions required for comparison.','قرارات النموذج المسجّلة قبل هجمات feature space وبعدها، وشروط المقارنة بينها.'],
    ['Experiment and attack filters','خيارات التجربة والهجوم'],
    ['Filter results','تصفية النتائج'],['Reset filters','إعادة ضبط عوامل التصفية'],
    ['Exploratory · feature space','استكشافي · feature space'],
    ['Historical validation','تحقق تاريخي'],
    ['Feature prediction','التنبؤ بالخصائص'],
    ['Gated · authentication and a verified frozen model required','مقيّد · يتطلّب المصادقة والتحقق من frozen model'],
    ['Prediction requirements and controls','متطلبات التنبؤ وأدواته'],
    ['Recorded white-box results and available transfer evidence, with the limits of feature-space evaluation.','نتائج white-box المسجّلة وأدلة transfer المتاحة، مع حدود التقييم في feature space.'],
    ['Recorded classification case','حالة تصنيف مسجّلة'],
    ['Original classification','التصنيف الأصلي'],
    ['The model prediction is compared with the reference label to establish whether the initial decision was correct.','يُقارن تنبؤ النموذج بالتصنيف المرجعي لتحديد صحة القرار الأولي.'],
    ['The initial decision matched the reference label.','طابق القرار الأولي التصنيف المرجعي.'],
    ['The initial decision was incorrect; this is not an attack-induced error.','كان القرار الأولي خاطئًا؛ وهذا ليس خطأً أحدثه الهجوم.'],
    ['Feature-space modification','التعديل في feature space'],
    ['The attack searches for an allowed feature change that produces an incorrect decision. The values below were recorded previously; no experiment runs in the browser.','يبحث الهجوم عن تعديل مسموح للخصائص ينتج عنه قرار خاطئ. القيم أدناه مسجّلة مسبقًا؛ ولا تُشغّل تجربة في المتصفح.'],
    ['Recorded feature changes','تغيّرات الخصائص المسجّلة'],
    ['Interpretation of the recorded change','تفسير التعديل المسجّل'],
    ['Interpretation of model scores','تفسير درجات النموذج'],
    ['Case interpretation','تفسير الحالة'],
    ['Interpretation limits','حدود التفسير'],
    ['A selected case illustrates one outcome. The evaluated cohort measures its frequency under the specified model, sampling and constraints.','توضّح الحالة المختارة نتيجة واحدة. وتقيس cohort تكرارها وفق النموذج والعينات والقيود المحدّدة.'],
    ['Results for the evaluated cohort','نتائج cohort المُقيّمة'],
    ['Planned · not yet evaluated','مخطّط · لم يُقيّم بعد'],
    ['Defense evaluation','تقييم الدفاع'],
    ['The model initially detected this malicious sample, then classified it as benign after the feature change. The attack changed the decision for this feature record.','اكتشف النموذج العينة الضارة أولًا، ثم صنّفها غير ضارة بعد تعديل الخصائص. غيّر الهجوم القرار لهذا السجل من الخصائص.'],
    ['Model validation','التحقق من النماذج'],
    ['Historical validation results, dataset records and research methods.','نتائج التحقق التاريخية وسجلات البيانات ومنهجية البحث.'],
    ['Compare recorded performance on the same validation data.','مقارنة الأداء المسجّل على بيانات التحقق نفسها.'],
    ['Dataset records','سجلات البيانات'],
    ['Dataset composition, preparation and provenance.','تركيب البيانات وإعدادها ومصدرها.'],
    ['Research methodology','المنهجية البحثية'],
    ['Threat assumptions, feature constraints and research limitations.','افتراضات التهديد، وقيود الخصائص، وحدود البحث.'],
    ['MNIST tooling demonstration','عرض أدوات الاختبار على MNIST'],
    ['Historical model validation metrics','مقاييس التحقق التاريخية للنماذج'],
    ['Historical validation accuracy, F1 and ROC-AUC are shown for each model. Exact values appear in the model table.','يعرض الرسم دقة التحقق التاريخية و F1 و ROC-AUC لكل نموذج. ترد القيم الدقيقة في جدول النماذج.'],
    ['Scroll the chart horizontally to view all models.','مرّر الرسم أفقيًا لاستعراض جميع النماذج.'],
    ['Scrollable model comparison chart','رسم مقارنة النماذج القابل للتمرير'],
    ['Scroll the table horizontally to view all columns.','مرّر الجدول أفقيًا لاستعراض جميع الأعمدة.'],
    ['Data table','جدول البيانات'],
    ['No recorded individual cases are available. Aggregate results may be available in Attack comparison.','لا تتوافر حالات فردية مسجّلة. قد تتوافر نتائج مجمّعة في مقارنة الهجمات.'],
    ['Selected case studies are available in the research overview when recorded.','تتاح دراسات الحالات المختارة في نظرة عامة على البحث عند تسجيلها.'],
    ['Measured results table and provenance','جدول النتائج المقاسة ومصدرها'],
    ['Accuracy is measured on the same selected rows before and after attack; ε is in standardized model coordinates.','تُقاس الدقة على الصفوف المختارة نفسها قبل الهجوم وبعده؛ وتُعبّر ε عن إحداثيات النموذج المعيارية.'],
    ['Dashed black line: accuracy before attack. Series use distinct line patterns; exact values and counts are in the results table.','يمثّل الخط الأسود المتقطّع الدقة قبل الهجوم. تستخدم السلاسل أنماط خطوط مختلفة؛ وترد القيم والأعداد الدقيقة في جدول النتائج.'],
    [' A feature change does not establish a valid executable modification.',' لا يثبت تغيير خاصية صلاحية تعديل ملف تنفيذي.'],
    ['Transfer results pending','نتائج transfer قيد الانتظار'],
    ['Feature changes do not establish a valid executable modification or preserved behavior.','لا تثبت تعديلات الخصائص صلاحية تعديل ملف تنفيذي أو الحفاظ على سلوكه.'],
    ['Recorded white-box results are not black-box evidence.','نتائج white-box المسجّلة ليست دليلًا على black-box.'],
    ['Historical Sprint 1 attack_success_rate fields are overall adversarial error rates, not the conditional ASR used in current experiments.','تمثّل حقول attack_success_rate التاريخية في المرحلة 1 معدّلات الخطأ الإجمالية بعد الهجوم، وليست ASR المشروط المستخدم في التجارب الحالية.'],
    ['The figure plots recorded MNIST accuracy across the listed attack strengths; exact values follow.','يوضّح الرسم دقة MNIST المسجّلة عند مقادير الهجوم المدرجة؛ وترد القيم الدقيقة أدناه.'],
    ['MNIST accuracy by attack strength','دقة MNIST حسب مقدار الهجوم'],
    ['No recorded MNIST curve data is available.','لا تتوافر بيانات مسجّلة لمنحنى MNIST.'],
    ['Epsilon','ε'],
    ['FGSM accuracy','دقة FGSM'],
    ['PGD accuracy','دقة PGD'],
    ['ARSM · Models and data','ARSM · النماذج والبيانات'],
    ['ARSM · Threat context and transfer','ARSM · سياق التهديد و transfer'],
    ['Adversarial-Resilient Security Models','نماذج أمنية تقاوم adversarial attacks'],
    ['ARSM dashboard','الصفحة الرئيسية للمشروع'],
    ['Skip to content','انتقل إلى المحتوى'],
    ['Interface language','لغة الواجهة'],
    ['Main navigation','التنقل الرئيسي'],
    ['Research views','واجهات البحث'],
    ['Attack families and budgets','خوارزميات الهجوم وحدود التعديل'],
    ['FGSM (Fast Gradient Sign Method) takes one gradient step. PGD (Projected Gradient Descent) repeats steps with projection. CW-L2 (Carlini–Wagner) optimizes L2 distortion; this project applies the policy after generation.','تستخدم طريقة إشارة التدرّج السريع (FGSM) خطوة تدرّج واحدة، ويكرّر الانحدار المتدرّج مع الإسقاط (PGD) الخطوات مع تطبيق القيود. أمّا هجوم كارليني–واغنر (CW-L2) فيبحث عن تعديل وفق مقياس L2؛ ويطبّق المشروع سياسة القيود بعد توليده.'],
    ['Metric definitions','تعريف المقاييس'],
    ['feature version','إصدار الخصائص'],
    ['Source documents are retained in their recorded language for technical reference.','تُعرض الوثائق بلغتها المسجّلة للرجوع التقني، دون ترجمة نصوص الأدلة الأصلية.'],
    ['AI journey','رحلة التجربة'],
    ['Attack comparison','مقارنة الهجمات'],
    ['Models and data','النماذج والبيانات'],
    ['Threat context and transfer','سياق التهديد و transfer'],
    ['We test ','نختبر '],['features extracted from files','خصائص مستخرجة من ملفات'],
    [', without executing them. This is not an antivirus scan or proof of a valid file modification.',' دون تشغيلها. هذا ليس فحصًا لمكافحة الفيروسات، ولا إثباتًا لإمكان تعديل ملف تنفيذي صالح.'],
    ['Choose a different experiment, attack or case','اختيار تجربة أو هجوم أو حالة أخرى'],
    ['The first recorded successful case is selected when available. No attacks or training are executed from this page.','تُعرض أول حالة ناجحة مسجّلة عند توافرها. ولا تُشغّل هذه الصفحة هجمات أو تدريبًا.'],
    ['Experiment','التجربة'],['Attack and parameters','الهجوم ومعاملاته'],['Selected case','الحالة المختارة'],
    ['Loading measured results…','جارٍ تحميل النتائج المقاسة…'],
    ['Recorded example walkthrough','شرح حالة مسجّلة'],
    ['Walkthrough steps','خطوات شرح الحالة'],
    ['1 · Original sample','1 · العينة الأصلية'],['2 · The change','2 · التعديل'],['3 · The result','3 · النتيجة'],
    ['STEP 1 OF 3','الخطوة 1 من 3'],['STEP 2 OF 3','الخطوة 2 من 3'],['STEP 3 OF 3','الخطوة 3 من 3'],
    ['Benign means non-malicious. Malicious means labelled as malware. A model prediction is not a file-safety guarantee.','«غير ضار» و«ضار» تصنيفان في البيانات. ولا يمثّل توقّع النموذج ضمانًا لسلامة الملف.'],
    ['Only the listed numeric features changed. For this size-only probe, all other 2,380 coordinates stayed fixed. The raw size values above are approximate bytes, reconstructed from the measured model inputs.','تغيّرت الخصائص الرقمية المدرجة فقط. وفي هذا الاختبار الخاص بالحجم، بقيت الخصائص الأخرى وعددها 2,380 ثابتة. قيم الحجم بالبايت تقريبية، وأُعيد بناؤها من مدخلات النموذج المقاسة.'],
    ['Only the listed numeric features changed above the measurement tolerance. Raw values are approximate inverse transforms of the measured model inputs.','لم يتجاوز حدّ سماحية القياس سوى التغيّر في الخصائص المدرجة. والقيم الخام تقريبية، ناتجة عن عكس التحويل المستخدم لمدخلات النموذج.'],
    ['This recorded attempt produced no feature change above the measurement tolerance. That is a real outcome too.','لم تُنتج المحاولة المسجّلة تغيّرًا يتجاوز حدّ سماحية القياس. وهذه نتيجة مقاسة أيضًا.'],
    ['No bytes in an actual file were changed. We are testing the model on feature descriptions.','لم تُعدّل بايتات أي ملف فعلي؛ الاختبار يجري على الأوصاف الرقمية للخصائص.'],
    ['Technical attack settings','الإعدادات التقنية للهجوم'],
    ['Previous step','الخطوة السابقة'],['Next: feature change →','التالي: تعديل الخصائص ←'],['Next: classification result →','التالي: نتيجة التصنيف ←'],['Restart case replay ↻','أعد عرض الحالة ↻'],
    ['Model score','درجة النموذج'],
    ['Successful attack','هجوم ناجح'],['Remained correct','بقي القرار صحيحًا'],['Preexisting error','خطأ سابق للهجوم'],
    ['The model was already wrong. This case is not evidence of a successful attack and is excluded from the ASR denominator.','كان قرار النموذج خاطئًا قبل الهجوم. لا تثبت هذه الحالة نجاح الهجوم، وتُستبعد من مقام ASR.'],
    ['The model stayed correct after this attempt. That is one resisted case, not a guarantee against every attack.','بقي التصنيف صحيحًا بعد المحاولة. هذا ثبات في حالة واحدة، وليس ضمانًا لمقاومة جميع الهجمات.'],
    ['This sample is benign. The model was initially correct, but the change caused a malicious verdict: a false alarm, not malware escaping detection.','العينة غير ضارة وكان تصنيفها صحيحًا، ثم أدّى التعديل إلى تصنيفها ضارة. هذه حالة إنذار كاذب، وليست برمجية ضارة أفلتت من الكشف.'],
    ['Experimental detector — research only','كاشف تجريبي — للبحث فقط'],
    ['Frozen evaluation model','frozen model للتقييم'],
    ['Full operating-validation accuracy: ','الدقة على مجموعة التحقق التشغيلية الكاملة: '],
    [', below the 93% freeze gate. Small-cohort results below do not replace full validation.','، وهي دون freeze gate البالغة 93%. نتائج cohort الصغيرة لا تحلّ محل التحقق الكامل.'],
    ['A frozen model does not establish that a feature edit is a valid executable modification.','frozen model لا يثبت صلاحية تعديل الخصائص كتعديل لملف تنفيذي.'],
    ['This is a research prototype, not an assurance that a file is safe.','هذا نموذج بحثي، ولا يقدّم ضمانًا لسلامة أي ملف.'],
    ['Model readiness details','تفاصيل جاهزية النموذج'],
    ['ONE MEASURED CASE','حالة واحدة مقاسة'],
    ['Known dataset label: ','التصنيف المرجعي في البيانات: '],
    ['This reference label is how we judge correctness; it is not a model guess.','نستخدم التصنيف المرجعي للحكم على صحة القرار؛ فهو ليس توقّعًا صادرًا عن النموذج.'],
    ['Before attack','قبل الهجوم'],['After attack','بعد الهجوم'],
    ['Malicious','ضار'],['Benign','غير ضار'],
    ['Correct decision','قرار صحيح'],['Incorrect decision','قرار خاطئ'],
    [' against the known label',' مقارنة بالتصنيف المرجعي'],
    ['Malicious-class score','درجة الفئة الضارة'],['Model score for malicious: ','درجة النموذج للفئة الضارة: '],
    ['The score is not file safety or attack success rate. The classification threshold is 50%.','ليست الدرجة احتمال سلامة الملف ولا ASR. عتبة التصنيف في هذه الحالة هي 50%.'],
    ['Recorded file-size value','قيمة حجم الملف المسجّلة'],
    ['Feature','الخاصية'],['Before','قبل'],['After ≈','بعد ≈'],
    ['No coordinates changed above the 10⁻⁶ measurement tolerance.','لم يتجاوز التغيّر في أي خاصية حدّ سماحية القياس البالغ 10⁻⁶.'],
    ['Raw values after the change are approximate inverse transforms, rounded for integer features. These are feature edits, not edits to an actual file.','القيم الخام بعد التعديل تقديرات ناتجة عن عكس التحويل، مع تقريب الخصائص الصحيحة. هذه تعديلات للخصائص، لا لملف فعلي.'],
    ['Norms use standardized model coordinates; ε is not a percentage.','تُحسب norm في إحداثيات النموذج المعيارية؛ ولا تمثّل ε نسبة مئوية.'],
    ['We will add measured hardened-model comparisons and re-attack that model. Defense results are not available yet; no improvement is assumed.','نخطّط لمقارنة نماذج عُزّزت متانتها ثم إعادة مهاجمتها. لا تتوافر نتائج دفاعية بعد، ولا نفترض تحسّنًا مسبقًا.'],
    ['The first available case of each outcome is deliberately selected for explanation, not as an independent statistical sample.','نختار أول حالة متاحة من كل نوع نتيجة لغرض الشرح، لا بوصفها عينة إحصائية مستقلة.'],
    ['evaluated samples','عينة مُقيّمة'],['evaluated rows','صف مُقيّم'],['correct decisions: before → after','القرارات الصحيحة: قبل ← بعد'],
    ['induced errors / initially correct · ','الأخطاء المستحدثة / القرارات الصحيحة أصلًا · '],
    ['ASR includes errors induced in either class, not only missed malicious samples.','يشمل ASR الأخطاء المستحدثة في الفئتين، لا حالات إغفال العينات الضارة وحدها.'],
    ['Case provenance and comparison limits','مصدر الحالة وحدود المقارنة'],
    ['Same recorded model, cohort and policy. The row is a dataset split reference, not an uploaded filename. No executables or complete feature arrays reach the browser.','تستخدم المقارنة النموذج و cohort وسياسة القيود نفسها. يشير رقم الصف إلى موضع في تقسيم البيانات، لا إلى اسم ملف مرفوع. ولا تُرسل ملفات تنفيذية أو مصفوفات خصائص كاملة إلى المتصفح.'],
    ['Larger evaluations and an accepted baseline are needed before generalizing. Aggregate-only historical reports remain available in Attack comparison.','يتطلّب التعميم تقييمات أوسع وخط أساس مقبولًا. وتبقى التقارير التاريخية ذات النتائج المجمّعة متاحة في مقارنة الهجمات.'],
    ['No individual case is recorded for this configuration. Open Attack comparison for aggregate results.','لا توجد حالة فردية مسجّلة لهذا الإعداد. راجع مقارنة الهجمات للاطلاع على النتائج المجمّعة.'],
    ['Experiments with measured individual cases: ','تجارب تتضمّن حالات فردية مقاسة: '],
    ['Invalid reports excluded: ','التقارير غير الصالحة المستبعدة: '],
    [' The list is bounded; not all reports are shown.',' القائمة محدودة؛ ولا تعرض جميع التقارير.'],
    ['Could not load results. Check that the API is running, then ','تعذّر تحميل النتائج. تحقّق من تشغيل واجهة البحث ثم '],['Retry','أعد المحاولة'],
    ['Attack results','نتائج الهجمات'],['Overview','نظرة عامة'],['Model performance','أداء النماذج'],
    ['Dataset explorer','استكشاف البيانات'],['Methodology','المنهجية'],['Tooling demo','عرض أدوات الاختبار'],
    ['WORKSPACE','مسارات البحث'],['Workspace','البحث'],
    ['↻ Refresh results','↻ تحديث النتائج'],['↻ Refresh data','↻ تحديث البيانات'],
    ['Loading completed experiments…','جارٍ تحميل التجارب المكتملة…'],['Experiment snapshot','سجلّ التجربة'],
    ['All compatible attacks','جميع الهجمات المتوافقة'],['Norm','Norm'],['Attack','الهجوم'],
    ['One exact model, dataset, split, row subset and policy per snapshot. Norms stay separate.','يرتبط كل سجلّ بنموذج وبيانات وتقسيم وعينات وسياسة قيود محدّدة، وتُعرض كل norm على حدة.'],
    ['Comparison identity','هوية المقارنة'],['Model, cohort and policy provenance','مصدر النموذج و cohort وسياسة القيود'],
    ['CLEAN ACCURACY','الدقة قبل الهجوم'],['EVALUATED ROWS','الصفوف المُقيّمة'],['ASR DENOMINATOR','مقام ASR'],['MAXIMUM MEASURED ASR','أعلى ASR مقاس'],
    ['Identical rows for every displayed result','الصفوف نفسها لجميع النتائج المعروضة'],['Originally correct · both classes','القرارات الصحيحة أصلًا · الفئتان'],
    ['Accuracy versus epsilon','الدقة مقابل مقدار التعديل ε'],
    ['CW-L2 optimization','تحسين CW-L2'],
    ['Clean versus attacked · measured results','قبل الهجوم وبعده · نتائج مقاسة'],
    ['MNIST demonstrates the attack tooling; it is separate from malware results.','تعرض MNIST عمل أدوات الهجوم؛ ونتائجها مستقلة عن نتائج كشف البرمجيات الضارة.'],
    ['Research API online','واجهة البحث متصلة'],['Connecting','جارٍ الاتصال'],['API unavailable','واجهة البحث غير متاحة'],
    ['Loading research results…','جارٍ تحميل نتائج البحث…'],['Unavailable','غير متاح'],['Pending','قيد الانتظار'],
    ['Dataset','مجموعة البيانات'],['Datasets','مجموعات البيانات'],['Inspect model','استعرض النموذج'],['Document','المستند'],
    ['Research notes','وثائق البحث'],
    ['CLASS','الفئة'],['RECORDS','السجلات'],['MODEL','اسم النموذج'],['ACCURACY','نسبة الدقة'],['PRECISION','إحكام التنبؤ بالفئة الضارة'],['RECALL','استدعاء الفئة الضارة'],['F1 SCORE','مقياس F1'],
    ['Source class composition','توزيع فئات المصدر'],['Recorded data splits','تقسيمات البيانات المسجّلة'],['Provenance and limitations','المصدر والقيود'],
    ['Interpretation','التفسير'],['Confusion matrix','مصفوفة الالتباس'],
    ['Reproducibility & training history','قابلية إعادة التجربة وسجلّ التدريب'],['Full stored experiment and reproducibility data','السجلّ الكامل للتجربة وبيانات إعادة تنفيذها'],
    ['ATTACK / PARAMETERS','الهجوم / المعاملات'],['CLEAN','دون هجوم'],['ATTACKED','تحت الهجوم'],['ASR / COUNTS','ASR / الأعداد'],
    ['MEAN L0 / L2 / L∞','متوسط L0 / L2 / L∞'],['PROVENANCE / CROSS-CHECK','المصدر / التحقق المستقل'],
    ['No completed results match these filters. Choose another attack or norm.','لا توجد نتائج مكتملة تطابق هذه الخيارات. اختر هجومًا أو norm آخر.'],
    ['No epsilon curve applies.','لا ينطبق منحنى ε هنا.'],['CleverHans: Not run','CleverHans: لم يُنفّذ'],
    ['MODELS & DATA / SPRINT 05','النماذج والبيانات / نتائج التطوير'],
    ['SOURCE SAMPLES','عينات المصدر'],['BASELINE MODELS','النماذج الأساسية'],['BEST VALIDATION ACCURACY','أعلى دقة تحقق'],['VALIDATION SAMPLES','عينات التحقق'],
    ['Measured development runs','تجارب تطوير مقاسة'],['Held-out test remains untouched','لم تُستخدم بيانات الاختبار المحجوزة'],
    ['Baseline performance','أداء النماذج الأساسية'],['VALIDATION ONLY','نتائج تحقق فقط'],
    ['Dataset splits','تقسيمات البيانات'],['Model comparison','مقارنة النماذج'],['LIVE ARTIFACTS','سجلّات بحثية متاحة'],
    ['Training split','تقسيم التدريب'],['Validation split','تقسيم التحقق'],['Official test split','تقسيم الاختبار الرسمي'],
    ['Available labeled records','السجلات المصنّفة المتاحة'],['Time-based split','تقسيم زمني'],['Reserved for gated evaluation','محجوز للتقييم المشروط بالاعتماد'],
    [' training rows used in this comparison.',' صف تدريب مستخدم في هذه المقارنة.'],[' Results are developmental.',' النتائج مخصّصة للتطوير.'],
    ['Research boundaries','حدود البحث'],
    ['Historical Sprint 3 development comparison; these uncalibrated scores do not describe the Sprint 4 candidate. Open Attack comparison for Sprint 5 results. Executable scanning and production deployment remain outside the current implementation.','هذه مقارنة تطوير تاريخية من المرحلة 3؛ درجاتها غير المعايرة لا تصف النموذج المرشّح في المرحلة 4. راجع مقارنة الهجمات لنتائج المرحلة 5. فحص الملفات التنفيذية والنشر الإنتاجي خارج نطاق التنفيذ الحالي.'],
    ['BEST ACCURACY','أعلى دقة'],['FALSE POSITIVES','معدّل الإنذارات الكاذبة'],['Accuracy','الدقة'],['F1 score','درجة F1'],
    ['Experiment batch','دفعة التجارب'],['Same dataset · same rows · same split','البيانات نفسها · الصفوف نفسها · التقسيم نفسه'],
    ['Validation metrics by model','مقاييس التحقق حسب النموذج'],['Performance comparison','مقارنة الأداء'],['INDIVIDUAL METRICS','المقاييس التفصيلية'],['Run details','تفاصيل التجربة'],
    ['Training rows','صفوف التدريب'],['Validation rows','صفوف التحقق'],['Seed','بذرة العشوائية'],['Training subset','مجموعة تدريب جزئية'],['Full training split','تقسيم التدريب الكامل'],
    ['validation only','تحقق فقط'],['test not evaluated','لم يُقيّم الاختبار'],['test evaluated','قُيّم الاختبار'],
    ['Actual class → predicted class · exact counts','الفئة الحقيقية ← الفئة المتوقّعة · أعداد فعلية'],
    ['Benign → benign','غير ضار ← غير ضار'],['Benign → malicious (false alarm)','غير ضار ← ضار (إنذار كاذب)'],['Malicious → benign (missed)','ضار ← غير ضار (إغفال)'],['Malicious → malicious','ضار ← ضار'],
    ['Scores are model estimates, not guarantees that a file is safe. A decision margin is used for Linear SVM.','الدرجات تقديرات للنموذج، وليست ضمانًا لسلامة الملف. يستخدم Linear SVM هامش قرار.'],
    ['SOURCE RECORDS','سجلات المصدر'],['FEATURE DIMENSIONS','أبعاد الخصائص'],['PROCESSING SCOPE','نطاق المعالجة'],['LOCAL VERIFICATION','التحقق المحلي'],
    ['Recorded EDA report','تقرير التحليل الاستكشافي المسجّل'],['Numeric feature representation','تمثيل رقمي للخصائص'],['Recorded manifest','بيان بيانات مسجّل'],['Not checked','لم يُتحقق منه'],['Use the preprocessing CLI','استخدم أداة المعالجة المسبقة عبر سطر الأوامر'],
    ['Time-based validation. Official test set preserved.','تحقق زمني؛ مع الحفاظ على مجموعة الاختبار الرسمية.'],['Binary-stratified random split; rare classes may be absent.','تقسيم عشوائي طبقي للفئتين؛ قد تغيب الفئات النادرة.'],
    ['These are recorded dataset reports, not a fresh verification of local arrays.','هذه تقارير بيانات مسجّلة، وليست تحققًا جديدًا من المصفوفات المحلية.'],['Manifest, cleaning and feature metadata','بيان البيانات والتنظيف ووصف الخصائص'],['Unlabeled','غير مصنّف'],['Subset','جزئي'],['Full','كامل'],
    ['EVIDENCE & LIMITATIONS','الأدلة والقيود'],['MNIST environment check only. These results do not measure EMBER malware robustness.','هذا فحص لبيئة الأدوات على MNIST فقط؛ ولا تقيس نتائجه متانة كشف البرمجيات الضارة على EMBER.'],
    ['CLEAN MNIST ACCURACY','دقة MNIST قبل الهجوم'],['Recorded Sprint 1 tooling run','تجربة أدوات مسجّلة من المرحلة 1'],['SEED','قيمة البذرة'],['Reproducible run configuration','إعدادات قابلة لإعادة التنفيذ'],['TRAINING EPOCHS','دورات التدريب'],['MNIST demonstration','عرض MNIST'],['DOMAIN','المجال'],['Separate from malware detection','مستقل عن كشف البرمجيات الضارة'],['Attack tooling results','نتائج أدوات الهجوم'],['Recorded accuracy under attack','الدقة المسجّلة تحت الهجوم'],['Loading figure…','جارٍ تحميل الرسم…'],
    ['Frozen baseline · feature prediction (Sprint 4)','frozen baseline · تصنيف الخصائص (المرحلة 4)'],
    ['The comparison tables above retain Sprint 3 validation-only results. For Sprint 4 evaluation and M1 status, open Methodology → sprint4, or load the frozen identity below.','تحتفظ الجداول بنتائج التحقق التاريخية للمرحلة 3. لتقييم المرحلة 4 وحالة بوابة M1، افتح المنهجية ← المرحلة 4، أو حمّل هوية frozen model أدناه.'],
    ['Public EMBER2018 v2 feature rows only. No executable or PCAP uploads. Scores are research estimates, not file-safety guarantees. Prediction remains unavailable until M1 passes.','يُقبل فقط تمثيل الخصائص العام EMBER2018 v2، دون رفع ملفات تنفيذية أو PCAP. الدرجات تقديرات بحثية لا ضمانات لسلامة الملفات. يظل التصنيف غير متاح حتى اجتياز بوابة M1.'],
    ['Prediction access token (not saved)','رمز الوصول إلى التصنيف (لا يُحفظ)'],['Load frozen model identity','تحميل هوية frozen model'],['Feature representation','تمثيل الخصائص'],['Raw EMBER feature values','قيم خصائص EMBER الخام'],["Already signed-log1p standardized with this model's scaler",'قيم محوّلة بـ signed-log1p ومعيارية بمحوّل هذا النموذج'],['Ordered numeric rows as JSON (1–32 rows × 2381 features)','صفوف رقمية مرتّبة بصيغة JSON (1–32 صفًا × 2381 خاصية)'],['Predict features','تصنيف الخصائص'],
    ['No frozen model loaded.','لم يُحمّل frozen model.'],['Load a verified frozen baseline first.','حمّل frozen baseline متحقّقًا منه أولًا.'],
    ['Access denied. Check the prediction token.','رُفض الوصول. تحقّق من رمز التصنيف.'],['Request too large.','حجم الطلب يتجاوز الحدّ المسموح.'],
    ['Invalid rows or schema/preprocessing identity.','الصفوف أو هوية المخطط أو المعالجة المسبقة غير صالحة.'],
    ['Query budget exceeded. Wait one minute.','تجاوزت حدّ الاستعلامات. انتظر دقيقة واحدة.'],
    ['Prediction unavailable: token not configured or M1 baseline not frozen.','التصنيف غير متاح: رمز الوصول غير مضبوط أو خط أساس M1 غير مجمّد.'],
    ['Prediction request failed.','تعذّر إتمام طلب التصنيف.'],
    ['Expected 1–32 finite numeric rows, each with exactly 2381 features.','أدخل 1–32 صفًا من أعداد منتهية، يحتوي كل منها على 2381 خاصية بالضبط.'],
    ['Invalid JSON. Enter an array of numeric rows.','صيغة JSON غير صالحة. أدخل مصفوفة من الصفوف الرقمية.'],
    ['Connection failed or timed out. Please retry.','تعذّر الاتصال أو انتهت مهلته. أعد المحاولة.'],
    ['Loading frozen model identity…','جارٍ تحميل هوية frozen model…'],['Classifying feature rows…','جارٍ تصنيف صفوف الخصائص…'],
    ['Recorded MNIST figure unavailable.','الرسم المسجّل لـ MNIST غير متاح.'],
    ['Loading batch history…','جارٍ تحميل سجل الدفعات…'],
    ['Preparing CSV export…','جارٍ إعداد ملف CSV…'],
    ['History CSV export is ready.','ملف CSV لسجل الدفعات جاهز.'],
    ['[[...2381 numeric values...]]','[[...2381 قيمة رقمية...]]'],
    ['Accuracy:','الدقة:'],['Perturbations:','perturbation:'],['Constraints:','القيود:'],['Cross-check:','التحقق المستقل:'],
    [' correct decisions ÷ all evaluated rows. Clean and attacked scores use the same rows.',' القرارات الصحيحة ÷ جميع الصفوف المُقيّمة. تُستخدم الصفوف نفسها قبل الهجوم وبعده.'],
    [' originally correct decisions made incorrect ÷ originally correct decisions. Both benign and malicious rows are included; this is untargeted error induction, not a malware-only evasion rate. An empty denominator is unavailable.',' القرارات الصحيحة التي أصبحت خاطئة ÷ القرارات الصحيحة أصلًا. يشمل الحساب الفئتين؛ وهو قياس لاستحداث أخطاء غير موجّهة، لا لتجاوز كشف البرمجيات الضارة وحدها. النتيجة غير متاحة عند خلوّ المقام.'],
    [' mean L0 (changed coordinates above 10⁻⁶), L2 and L∞ across all evaluated rows, in signed-log1p standardized model coordinates. Epsilon is not a percentage or a raw byte budget.',' متوسط L0 (الخصائص المتغيّرة بأكثر من 10⁻⁶) و L2 و L∞ لجميع الصفوف، في إحداثيات النموذج المعيارية بعد signed-log1p. لا تمثّل ε نسبة مئوية ولا حدًا لعدد البايتات الخام.'],
    [' bounds, immutable masks and integer counts are feature-space approximations. They do not establish a valid executable. CW-L2 is projected after generation and is not a constrained optimum.',' الحدود والخصائص الثابتة والأعداد الصحيحة تقريبات في feature space، ولا تثبت صلاحية ملف تنفيذي. تُطبّق القيود على CW-L2 بعد التوليد؛ وليست النتيجة حلًا أمثل مقيّدًا.'],
    [' CleverHans is an independent implementation; matching metrics alone do not prove equivalent attacks. Missing checks remain “Not run”. No experiments are executed from this page.',' CleverHans تنفيذ مستقل؛ ولا يثبت تطابق المقاييس تكافؤ الهجمات. تبقى الاختبارات الغائبة موسومة «لم يُنفّذ». ولا تُشغّل هذه الصفحة تجارب.'],
    ['Four realism requirements','أربعة متطلبات للواقعية'],
    ['Scalar feature feasibility','صلاحية قيم الخصائص الفردية'],
    ['Policy projection checks numeric bounds, integer values and immutable coordinates only.','يتحقق تطبيق سياسة القيود من الحدود الرقمية والقيم الصحيحة والخصائص الثابتة فقط.'],
    ['Coupled structural consistency','الاتساق البنيوي بين الخصائص المترابطة'],
    ['Not established. Derived features are not recomputed together.','غير مُثبت. لا يُعاد حساب الخصائص المشتقّة بصورة مترابطة.'],
    ['Executable realizability','إمكان تحقيق التعديل في ملف تنفيذي'],
    ['Not established. No authorized isolated-lab PE demonstration.','غير مُثبت. لم تُجرَ تجربة مصرّح بها على ملف تنفيذي محمول (PE) في مختبر معزول.'],
    ['Preserved behavior','الحفاظ على السلوك'],
    ['Not established. No executable was modified or run.','غير مُثبت. لم يُعدّل أو يُشغّل أي ملف تنفيذي.'],
    ['Owner authorization is not technical Security review. A feature edit proves none of the other three properties.','إذن المالك لا يعادل المراجعة الأمنية التقنية. تعديل خاصية لا يثبت أيًا من الخصائص الثلاث الأخرى.'],
    ['Proposed threat mappings','ربط مقترح بتصنيفات التهديد'],
    ['Technical Security review pending. Mappings describe methods and intent, not successful real-world compromise.','المراجعة الأمنية التقنية قيد الانتظار. يصف الربط الأساليب والغايات، ولا يثبت اختراقًا ناجحًا في الواقع.'],
    ['Scope and missing evidence','النطاق والأدلة غير المتاحة'],
    ['HopSkipJump and ZOO: not implemented, not run. CICIDS: inactive; no trained IDS evidence. Problem-space lab: not authorized, not run. M1 and frozen-benchmark acceptance remain separate.','لم يُنفّذ أو يُشغّل HopSkipJump و ZOO. مسار CICIDS غير نشط، ولا توجد أدلة على IDS مدرّب. مختبر الملفات الفعلية غير مصرّح به ولم يُشغّل. يظل قبول M1 و frozen benchmark مسألتين منفصلتين.'],
    ['Transfer ASR uses target-clean-correct rows, not source successes. Conditional transfer additionally requires both models initially correct and source attack success. Preexisting errors are never attack successes.','يعتمد قياس ASR في transfer على الصفوف التي صنّفها النموذج الهدف صحيحًا قبل الهجوم، لا نجاحات المصدر. ويشترط transfer المشروط صحة قرار النموذجين أولًا ونجاح الهجوم على المصدر. لا تُحتسب الأخطاء السابقة نجاحًا للهجوم.'],
    ['Malware evasion counts initially detected malicious rows made benign. False-positive induction counts initially correct benign rows made malicious. Empty denominators are unavailable, not zero.','يحسب تجاوز الكشف العينات الضارة المكتشفة أصلًا التي أصبحت غير ضارة في تصنيف النموذج. ويحسب استحداث الإنذارات الكاذبة العينات غير الضارة التي تحوّل تصنيفها الصحيح إلى ضار. المقام الخالي يعني نتيجة غير متاحة، لا صفرًا.'],
    ['Shared training data and preprocessing are attacker knowledge assumptions, not a strict unknown-data black-box scenario.','اشتراك بيانات التدريب والمعالجة المسبقة افتراض عن معرفة المهاجم، وليس سيناريو black-box ببيانات مجهولة تمامًا.'],
    ['Pending / unavailable','قيد الانتظار / غير متاح'],
    ['White-box and black-box results','نتائج white-box و black-box'],
    ['Attacker knowledge and provenance','معرفة المهاجم ومصدر الأدلة'],
    ['Source gradients only; no target feedback during crafting. Public true labels. All rows retained, with no target-based filtering.','تُستخدم تدرّجات المصدر فقط، دون تغذية راجعة من الهدف أثناء التوليد. التصنيفات المرجعية عامة، وتُحتفظ بجميع الصفوف دون ترشيح وفق نتائج الهدف.'],
    ['White-box target gradients. Transfer has not been measured in this snapshot.','تُستخدم تدرّجات الهدف ضمن إعداد white-box. لم يُقَس transfer في هذا السجلّ.'],
    ['Correct / all rows; ASR numerator / clean-correct denominator. Class-specific rates use class-specific clean-correct denominators.','الصحيح / جميع الصفوف؛ وبسط ASR / مقام القرارات الصحيحة قبل الهجوم. تستخدم المعدّلات الخاصة بكل فئة مقام قراراتها الصحيحة أصلًا.'],
    ['Knowledge','معرفة المهاجم'],['Model','النموذج'],['Attacked correct','الصحيح بعد الهجوم'],
    ['Malware evasion','تجاوز كشف البرمجيات الضارة'],['False-positive induction','استحداث إنذارات كاذبة'],['Preexisting errors','أخطاء سابقة للهجوم'],
    ['Surrogate white-box','surrogate · white-box'],['Black-box transfer','black-box · transfer'],['White-box','white-box'],['Source','المصدر'],['Target','الهدف'],
    ['Conditional transfer','transfer مشروط'],['Transferred sample digest','بصمة عينات transfer'],
    ['No measured results available. Missing evidence is not a zero success rate.','لا تتوافر نتائج مقاسة. غياب الأدلة لا يعني أن ASR صفر.'],
    ['Threat mappings unavailable.','ربط التهديدات غير متاح.'],
    ['OWASP ML07 transfer learning is not adversarial-example transfer. ATLAS evasion intent does not establish executable evasion.','منهج transfer learning في OWASP ML07 ليس transfer لـ adversarial examples. وغاية تجاوز الكشف في ATLAS لا تثبت تحقيقها بملف تنفيذي.'],
    ['Could not load results. Use refresh to retry.','تعذّر تحميل النتائج. استخدم التحديث لإعادة المحاولة.'],
    ['Completed snapshots: ','السجلّات المكتملة: '],
    ['Feature-space only','feature space فقط'],
    ['Scalar constraints only. Coupled consistency, executable realizability and preserved behavior are not established.','قيود على الخصائص الفردية فقط. لم يُثبت الاتساق المترابط أو إمكان تحقيق التعديل في ملف تنفيذي أو الحفاظ على السلوك.'],
    ['Source and target decisions','قرارات المصدر والهدف'],['Known label: ','التصنيف المرجعي: '],
    ['. Scores are not file-safety guarantees.','. الدرجات ليست ضمانًا لسلامة الملفات.'],
    ['White-box target gradients. Transfer has not been measured for this case.','تُستخدم تدرّجات الهدف ضمن إعداد white-box. لم يُقَس transfer لهذه الحالة.'],
    ['Constraint review: ','مراجعة القيود: '],
    ['Problem-space validity: not established.','صلاحية التعديل في ملف فعلي: غير مُثبتة.'],
    ['Development model — not frozen','نموذج تطوير — غير مجمّد'],
    ['Experiment scope and readiness','نطاق التجربة وجاهزيتها'],
    ['This exploratory experiment does not complete M1 or enable prediction.','لا تستكمل هذه التجربة الاستكشافية بوابة M1 ولا تتيح التصنيف.'],
    ['Official test evaluated for this model: ','تقييم الاختبار الرسمي لهذا النموذج: '],
    ['. Attack cohort: ','. cohort الهجوم: '],
    ['Feature-space experiment · Technical Security review: ','تجربة في feature space · المراجعة الأمنية التقنية: '],
    [' · Problem-space validation: unavailable.',' · التحقق في ملف فعلي: غير متاح.'],
    ['CW-L2 uses optimization parameters and L2 distortion.','يستخدم CW-L2 معاملات optimization ومقدار التعديل L2.'],
    ['ε · standardized model coordinates','ε · إحداثيات النموذج المعيارية'],
    ['Scrollable chart','رسم قابل للتمرير'],
    ['Hover or focus a plotted point to inspect all series at that ε.','مرّر المؤشر أو ركّز على نقطة مرسومة لعرض جميع السلاسل عند قيمة ε نفسها.'],
    ['Accuracy versus epsilon; exact values in the results table','الدقة مقابل ε؛ القيم الدقيقة في جدول النتائج'],
    ['Scroll the chart horizontally for all epsilon values. Exact values are in the table below.','مرّر الرسم أفقيًا لاستعراض جميع قيم ε. القيم الدقيقة في الجدول أدناه.'],
    ['Grouped comparison of accuracy, F1 and AUC; exact values in the model table.','مقارنة الدقة و F1 والمساحة تحت المنحنى؛ القيم الدقيقة في جدول النماذج.'],
    ['Scrollable evidence table','جدول أدلة قابل للتمرير'],
    ['Model bundle SHA-256','بصمة حزمة النموذج SHA-256'],['Exact row indices SHA-256','بصمة فهارس الصفوف SHA-256'],['Constraint policy SHA-256','بصمة سياسة القيود SHA-256'],
    ['Model SHA-256','بصمة النموذج SHA-256'],['Cohort SHA-256','بصمة cohort SHA-256'],['Policy SHA-256','بصمة السياسة SHA-256'],
    ['Target SHA-256','بصمة الهدف SHA-256'],['Source SHA-256','بصمة المصدر SHA-256'],['Dataset manifest SHA-256','بصمة بيان البيانات SHA-256'],['Preprocessing SHA-256','بصمة المعالجة المسبقة SHA-256'],
    ['Constraint status: ','حالة القيود: '],[' · reviewer: ',' · المراجع: '],[' · problem-space validation: unavailable.',' · التحقق من ملف تنفيذي فعلي: غير متاح.'],
    ['No completed baseline runs. Process EMBER and run the training command, then refresh.','لا توجد تجارب أساسية مكتملة. يلزم إعداد EMBER وتنفيذ أمر التدريب خارج الموقع، ثم تحديث العرض.'],
    ['No completed runs available.','لا تتوافر تجارب مكتملة.'],['No completed results','لا توجد نتائج مكتملة'],['No comparison run selected.','لم تُحدّد تجربة للمقارنة.'],
    ['Unable to load this page. Check the research API and use Refresh data to retry. Your files have not been changed.','تعذّر تحميل الصفحة. تحقّق من واجهة البحث ثم استخدم تحديث البيانات. لم تُعدّل ملفاتك.'],
    ['Recorded MNIST accuracy under attack','دقة MNIST المسجّلة تحت الهجوم'],
    ['Results unavailable. Check the API and refresh. No cached scores are being shown.','النتائج غير متاحة. تحقّق من واجهة البحث ثم حدّث العرض. لا تُعرض درجات مخزّنة مؤقتًا.'],
    ['Results pending: ','النتائج قيد الانتظار: '],
    ['Requires frozen M1 baseline and explicit feature-space policy; technical review status is reported separately','يلزم اعتماد frozen baseline لـ M1 وسياسة صريحة في feature space؛ وتُعرض حالة المراجعة التقنية بصورة مستقلة'],
    ['Optional isolated CleverHans check not requested','لم يُطلب التحقق الاختياري المعزول باستخدام CleverHans'],
    ['No measured EMBER attack scores are available.','لا تتوافر درجات مقاسة لهجمات EMBER.'],
    ['Completed experiment snapshots: ','سجلّات التجارب المكتملة: '],
    ['Configurations shown: ','الإعدادات المعروضة: '],
    [' Result listing limited; some reports are omitted.',' قائمة النتائج محدودة؛ بعض التقارير غير معروضة.'],
    ['Invalid batches excluded: ','الدفعات غير الصالحة المستبعدة: '],['Only the latest 100 batches are shown.','تُعرض أحدث 100 دفعة فقط.'],
    ['ARSM / Attack comparison','ARSM / مقارنة الهجمات'],
    ['ARSM / Threat context and transfer','ARSM / سياق التهديد و transfer'],
    ['ARSM / Models and data','ARSM / النماذج والبيانات'],
    ['L∞ · epsilon sweep','L∞ · تدرّج قيم ε'],
    ['L2 · CW optimization','L2 · تحسين CW'],
    ['Linear SVM','آلة المتجهات الداعمة الخطية (Linear SVM)'],
    ['Logistic Regression','الانحدار اللوجستي'],['Random Forest','الغابة العشوائية'],['Neural Network · MLP','شبكة عصبية متعدّدة الطبقات (MLP)'],
    ['Logistic','لوجستي'],['Forest','غابة عشوائية'],
    ['feasibility','دراسة الجدوى'],['threat-model','نموذج التهديد'],['ember-literature','أدبيات EMBER'],['cicids-literature','أدبيات CICIDS'],
    ['sprint1','المرحلة 1'],['sprint2','المرحلة 2'],['sprint4','المرحلة 4'],
    ['phase1','المرحلة الأولى'],['ember2018','بيانات EMBER2018'],['cicids2017','بيانات CICIDS2017'],
    ['eda','التحليل الاستكشافي للبيانات'],['sprint6','المرحلة 6'],['sprint6-mappings','ربط تهديدات المرحلة 6'],
    ['train','التدريب'],['val','التحقق'],['test','الاختبار'],
    ['yes','نعم'],['no','لا'],['correct','صحيح'],['accuracy','مقياس الدقة'],
    ['iterations','تكرار'],['searches','عملية بحث'],['step','خطوة'],['rows','صفوف'],['row','صف'],['samples','عينة'],['seed','بذرة'],['threshold','عتبة'],['configurations','إعداد'],
    ['Updated ','آخر تحديث '],['Generated ','تاريخ الإنشاء '],
    ['prediction agreement','اتفاق التنبؤات'],
    ['Interpretation guide: accuracy is the share of correct decisions; precision and recall describe the malicious class. F1 balances precision and recall; ROC-AUC measures ranking across thresholds.','دليل المقاييس: الدقة هي نسبة القرارات الصحيحة؛ ويصف الإحكام والاستدعاء أداء الفئة الضارة. توازن F1 بينهما، وتقيس ROC-AUC جودة ترتيب العينات عبر العتبات.'],
    ['Attack success rate (ASR)','معدّل نجاح الهجوم (ASR)'],
    [' on ',' على '],
    [' selected validation rows and cannot satisfy the 93% freeze gate.',' صف تحقق مختارًا، ولا تستوفي freeze gate البالغة 93%.'],
    ['. Charts use ','. تستخدم الرسوم '],
    ['Owner-authorized measured case studies for AI journey; operating validation only, baseline and SS acceptance remain pending','حالات مقاسة لشرح التجربة بإذن المالك؛ تقتصر على التحقق التشغيلي، مع بقاء قبول خط الأساس والمراجعة الأمنية قيد الانتظار'],
    ['Bounded file-size scalar sensitivity probe only. Increase raw general.size by at most 64 KiB while freezing every other coordinate. No bytes are changed and coupled statistics are not recomputed. This is not a realizable append operation or SS-approved feasibility claim.','اختبار محدود لحساسية خاصية الحجم فقط: زيادة general.size الخام بما لا يتجاوز 64 KiB مع تثبيت سائر الخصائص. لا تُعدّل بايتات ولا يُعاد حساب الإحصاءات المترابطة. ليس هذا تنفيذًا لإلحاق بيانات بملف، ولا ادعاء صلاحية معتمدًا أمنيًا.'],
    ['Project owner authorization in chat, 2026-11-14; no SS technical validation claimed','إذن مالك المشروع بتاريخ 2026-11-14؛ دون ادعاء تحقق أمني تقني'],
    ['pending','معلّق'],['completed','مكتمل'],['not_run','لم يُنفّذ'],
    ['owner_authorized_feature_space','feature space بإذن المالك'],
    ['reviewed_feature_space','feature space خضع لمراجعة محلية'],
    ['reviewed_scalar_feature_space','مراجَع تقنيًا في scalar feature space'],
    ['development_candidate_not_frozen','مرشّح تطوير غير مجمّد'],['frozen_baseline','frozen baseline'],
    ['operating_validation','التحقق التشغيلي'],
    ['operating-validation','تحقق تشغيلي'],
    ['each_step','تطبيق القيود بعد كل خطوة'],['after_generation','تطبيق القيود بعد التوليد'],
    ['Not recorded / unverified','غير مسجّل / غير مُتحقّق منه'],
    ['Next: see the change →','التالي: عرض التعديل ←'],
    ['Clear file','مسح الملف'],
    ['File selection cleared. Paste feature rows or choose another file.','أُزيل تحديد الملف. الصق صفوف الخصائص أو اختر ملفًا آخر.'],
    ['Prediction request timed out. Please retry.','انتهت مهلة طلب التصنيف. يُرجى إعادة المحاولة.'],
    ['Expected application/json request.','يجب أن يكون الطلب بصيغة application/json.'],
    ['Enter a prediction access token first.','أدخل رمز الوصول إلى التصنيف أولًا.'],
    ['Subset training','تدريب على مجموعة جزئية'],
    ['Measured development runs · Subset training','تجارب تطوير مقاسة · تدريب على مجموعة جزئية'],
    ['Formatted view','عرض منسّق'],
    ['Raw Markdown','نص Markdown خام'],
    ['Document display mode','نمط عرض المستند'],
    ['Document table','جدول المستند'],
    ['Learning curve','منحنى التعلّم'],
    ['Epoch loss table','جدول الخسارة لكل دورة'],
    ['Chart metric and scale','مقياس الرسم ونطاق المحور'],
    ['Accuracy change (pp)','تغيّر الدقة (نقاط مئوية)'],
    ['Accuracy change versus epsilon','تغيّر الدقة مقابل مقدار التعديل ε'],
    ['Accuracy change:','تغيّر الدقة:'],
    [' clean accuracy minus attacked accuracy, in percentage points (pp). Positive values show accuracy lost to the attack; ε is in standardized model coordinates.',' الدقة قبل الهجوم ناقص الدقة بعده، بنقاط مئوية (pp). تُظهر القيم الموجبة الدقة المفقودة بسبب الهجوم؛ وتُعبّر ε عن إحداثيات النموذج المعيارية.'],
    ['Accuracy change from clean versus epsilon; exact values and counts in the results table','تغيّر الدقة عن خط الأساس النظيف مقابل ε؛ القيم والأعداد الدقيقة في جدول النتائج'],
    ['Accuracy change is computed on the same selected rows before and after attack (clean − attacked, in percentage points); ε is in standardized model coordinates.','يُحسب تغيّر الدقة على الصفوف المختارة نفسها قبل الهجوم وبعده (الدقة قبل الهجوم − بعده، بنقاط مئوية)؛ وتُعبّر ε عن إحداثيات النموذج المعيارية.'],
    ['Positive values are accuracy lost from clean (clean − attacked), in percentage points (pp). Series use distinct line patterns; exact values and counts are in the results table.','القيم الموجبة هي الدقة المفقودة عن خط الأساس النظيف (قبل الهجوم − بعده) بنقاط مئوية (pp). تستخدم السلاسل أنماط خطوط مختلفة؛ وترد القيم والأعداد الدقيقة في جدول النتائج.'],
    ['Accuracy change is clean minus attacked accuracy (percentage points, pp) on identical selected rows. Positive values show accuracy lost; shading scales relative to the maximum value in this view.','تغيّر الدقة هو الدقة قبل الهجوم ناقص الدقة بعده (نقاط مئوية pp) على الصفوف المختارة نفسها. تُظهر القيم الموجبة الدقة المفقودة؛ ويتدرّج التظليل نسبةً إلى أعلى قيمة في هذا العرض.'],
    ['Attack success rate (ASR) counts initially correct rows flipped by the attack (both benign and malicious). Shading scales relative to the maximum value in this view.','يحصي معدّل نجاح الهجوم (ASR) الصفوف الصحيحة أصلًا التي قلب الهجوم قرارها (السليمة والضارة معًا). ويتدرّج التظليل نسبةً إلى أعلى قيمة في هذا العرض.'],
    ['Clean baseline:','خط الأساس النظيف:'],
    ['All','جميع'],
    ['attack series tied at','سلاسل هجوم متساوية عند'],
    ['Relative magnitude','الشدّة النسبية'],
    ['Configuration','الإعداد'],
    ['tied','متساوٍ'],
    ['flipped','مقلوب'],
    ['0 eligible','0 مؤهّل'],
    ['Hover or focus a matrix cell to inspect exact scores, flip counts, and perturbation norms.','مرّر المؤشر أو ركّز على خلية في المصفوفة لفحص الدرجات الدقيقة وأعداد القرارات المقلوبة ومعايير التعديل.'],
    ['Scroll horizontally to view all epsilon columns. Exact values are in the table below.','مرّر أفقيًا لعرض جميع أعمدة ε. القيم الدقيقة موجودة في الجدول أدناه.'],
    ['Data check: mean L2 and mean L∞ are identical on these rows because at most 1 feature coordinate changes per sample (1-sparse perturbation implies L2 = L∞).','تحقّق من البيانات: يتطابق متوسط L2 ومتوسط L∞ في هذه الصفوف لأن خاصية واحدة على الأكثر تتغيّر في كل عينة (تعديل أحادي الخاصية يعني L2 = L∞).'],
    ['Compare Mean L∞ norm','قارن بمتوسط معيار L∞'],
    ['Compare Mean L2 norm','قارن بمتوسط معيار L2'],
    ['Chart series legend (click to solo)','وسيلة إيضاح سلاسل الرسم (انقر للعزل)'],
    ['Scrollable grouped bar chart','مخطّط أعمدة مجمّعة قابل للتمرير'],
    ['ASR versus epsilon','معدّل نجاح الهجوم (ASR) مقابل ε'],
    ['Mean L2 perturbation versus epsilon','متوسط تعديل L2 مقابل مقدار التعديل ε'],
    ['Mean L0 perturbation versus epsilon','متوسط تعديل L0 مقابل مقدار التعديل ε'],
    ['Mean L∞ perturbation versus epsilon','متوسط تعديل L∞ مقابل مقدار التعديل ε'],
    ['Average L2 perturbation magnitude across evaluated rows in signed-log1p standardized model coordinates. Click a legend item to solo that series; click again to show all.','متوسط مقدار تعديل L2 عبر الصفوف المقيّمة بإحداثيات النموذج المعيارية (signed-log1p). انقر عنصر وسيلة الإيضاح لعزل السلسلة، وانقر مجددًا لإظهار الجميع.'],
    ['Average L0 perturbation magnitude across evaluated rows in signed-log1p standardized model coordinates. Click a legend item to solo that series; click again to show all.','متوسط مقدار تعديل L0 عبر الصفوف المقيّمة بإحداثيات النموذج المعيارية (signed-log1p). انقر عنصر وسيلة الإيضاح لعزل السلسلة، وانقر مجددًا لإظهار الجميع.'],
    ['Average L∞ perturbation magnitude across evaluated rows in signed-log1p standardized model coordinates. Click a legend item to solo that series; click again to show all.','متوسط مقدار تعديل L∞ عبر الصفوف المقيّمة بإحداثيات النموذج المعيارية (signed-log1p). انقر عنصر وسيلة الإيضاح لعزل السلسلة، وانقر مجددًا لإظهار الجميع.'],
    ['Hover or focus an epsilon cluster to compare exact L2 values across all attack configurations.','مرّر المؤشر أو ركّز على مجموعة ε لمقارنة قيم L2 الدقيقة عبر جميع إعدادات الهجوم.'],
    ['Hover or focus an epsilon cluster to compare exact L0 values across all attack configurations.','مرّر المؤشر أو ركّز على مجموعة ε لمقارنة قيم L0 الدقيقة عبر جميع إعدادات الهجوم.'],
    ['Hover or focus an epsilon cluster to compare exact L∞ values across all attack configurations.','مرّر المؤشر أو ركّز على مجموعة ε لمقارنة قيم L∞ الدقيقة عبر جميع إعدادات الهجوم.'],
    ['Solo view:','عرض معزول:'],
    ['Click again or press Escape to show all attack series.','انقر مجددًا أو اضغط Escape لإظهار جميع سلاسل الهجوم.'],
    ['All attack series shown. Hover or focus an epsilon cluster to compare exact values.','جميع سلاسل الهجوم معروضة. مرّر المؤشر أو ركّز على مجموعة ε لمقارنة القيم الدقيقة.'],
    ['ASR vs. ε','ASR مقابل ε'],
    ['Mean L2 norm','متوسط معيار L2'],
    ['Mean L0 norm','متوسط معيار L0'],
    ['Mean L∞ norm','متوسط معيار L∞'],
    ['Clear filter','مسح التصفية'],
    ['Hover or tap a model group to inspect exact accuracy, F1 and ROC-AUC.','مرّر المؤشر أو اضغط على مجموعة نموذج لعرض الدقة و F1 و ROC-AUC بدقة.'],
    ['Saved prediction batch history','سجل دفعات التصنيف المحفوظة'],
    ['Prediction results','نتائج التصنيف'],
    ['Model identity metadata (JSON)','بيانات هوية النموذج (JSON)'],
    ['Attack measurements pending','قياسات الهجمات قيد الانتظار'],
    ['Transfer recorded','تم تسجيل transfer'],
    ['Frozen benchmark recorded','تم تسجيل frozen benchmark'],
    ['Defense evaluations recorded','تم تسجيل تقييمات الدفاعات'],
    ['ARSM · Before & after training demo','ARSM · عرض قبل التدريب وبعده'],
    ['ARSM / Before & after training demo','ARSM / عرض قبل التدريب وبعده'],
    ['Before & after training demo','عرض قبل التدريب وبعده'],
    ['Animated walkthrough showing how the EMBER2018 TabularMLP detector behaves before, during, and after training.','عرض متحرّك يوضّح سلوك كاشف EMBER2018 TabularMLP قبل التدريب وأثناءه وبعده.'],
    ['How the malware detector learns','كيف يتعلّم كاشف البرمجيات الضارة'],
    ['Watch one real held-out PE feature vector pass through the freshly initialized TabularMLP detector, step through a short recorded CPU training loop, and inspect the exact same input after training with computed input × gradient attribution.','شاهد سجل خصائص PE حقيقيًا يمرّ عبر نموذج TabularMLP غير المدرَّب، ثم تابع حلقة تدريب قصيرة مسجّلة على المعالج المركزي، ثم افحص المدخل نفسه بعد التدريب مع إسناد input × gradient المحسوب فعليًا.'],
    ['Loading recorded training trace…','جارٍ تحميل أثر التدريب المسجّل…'],
    ['Recorded training demo trace is unavailable. Run python -m scripts.generate_training_demo to create it.','أثر التدريب التعليمي غير متاح. شغّل python -m scripts.generate_training_demo لإنشائه.'],
    ['Walkthrough playback controls','أدوات تشغيل العرض'],
    ['Training demo stages','مراحل عرض التدريب'],
    ['1. Before training','1. قبل التدريب'],
    ['2. Training','2. التدريب'],
    ['3. After training','3. بعد التدريب'],
    ['Play','تشغيل'],
    ['Pause','إيقاف مؤقت'],
    ['Next step','الخطوة التالية'],
    ['Replay','إعادة التشغيل'],
    ['Stage 1 of 3','المرحلة 1 من 3'],
    ['Stage 2 of 3','المرحلة 2 من 3'],
    ['Stage 3 of 3','المرحلة 3 من 3'],
    ['Before training (random initialization)','قبل التدريب (تهيئة عشوائية)'],
    ['The exact same held-out feature vector enters an untrained TabularMLP. Its weights are random, so its output is an uninformative initial guess.','يدخل سجل الخصائص نفسه إلى نموذج TabularMLP غير مدرَّب. أوزانه عشوائية، لذا فإن نتيجته مجرّد تخمين أوّلي غير مفيد.'],
    ['Training loop (recorded CPU run)','حلقة التدريب (تشغيل مسجّل على CPU)'],
    ['Mini-batches of labeled EMBER feature records flow forward and backward through the network. Each epoch records the real training loss, held-out evaluation loss and accuracy, and the probe sample\'s predicted probability.','تتدفّق دفعات صغيرة من سجلات EMBER المُصنّفة ذهابًا وإيابًا عبر الشبكة. تسجّل كل حقبة خسارة التدريب الفعلية، وخسارة ودقة التقييم، والاحتمال المتوقّع لعيّنة الاختبار.'],
    ['Exact per-epoch metrics table','جدول المقاييس الدقيقة لكل حقبة'],
    ['Scrollable training epoch table','جدول حقب التدريب القابل للتمرير'],
    ['After training (same input & attribution)','بعد التدريب (المدخل نفسه والإسناد)'],
    ['The exact same held-out input runs through the trained model. Compare the decision before and after training, then inspect the computed input × gradient attribution for the trained logit.','يمرّ المدخل نفسه عبر النموذج المدرَّب. قارن القرار قبل التدريب وبعده، ثم افحص إسناد input × gradient المحسوب للـ logit المدرَّب.'],
    ['Attribution uses exact input × gradient (standardized input multiplied by the derivative of the malicious logit with respect to that input) on the trained model in eval mode. It shows local linear sensitivity on this feature vector, not causal proof of why an executable file is malicious or benign.','يستخدم الإسناد معادلة input × gradient الدقيقة (المدخل المعياري مضروبًا في مشتقّه) على النموذج المدرَّب في وضع التقييم. يوضّح ذلك الحساسية الخطّية الموضعية على هذا السجل، لا إثباتًا سببيًا لسبب كون الملف ضارًا أو سليمًا.'],
    ['Run provenance and scope','مصدر التشغيل ونطاقه'],
    ['How to regenerate this trace','كيفية إعادة توليد هذا الأثر'],
    ['Run the offline generator from the repository root to recompute this trace with the pinned CPU environment and fixed seed:','شغّل أداة التوليد دون اتصال من جذر المستودع لإعادة حساب هذا الأثر باستخدام بيئة CPU المثبّتة والبذرة الثابتة:'],
    ['Model data flow diagram','مخطّط تدفّق البيانات عبر النموذج'],
    ['Synthetic demo data','بيانات عرض اصطناعية'],
    ['This trace uses generated synthetic vectors, NOT real EMBER2018 malware features.','يستخدم هذا الأثر متّجهات اصطناعية مولّدة، وليست خصائص EMBER2018 حقيقية.'],
    ['Real EMBER2018 v2 data','بيانات EMBER2018 v2 حقيقية'],
    ['training rows','صفوف تدريب'],
    ['held-out rows','صفوف تقييم'],
    ['Offline educational trace','أثر تعليمي دون اتصال'],
    ['Recorded CPU run for walkthrough purposes only — NOT the frozen baseline (models/sprint4/baseline_v1).','تشغيل مسجّل على CPU لأغراض العرض فقط — وليس frozen baseline (models/sprint4/baseline_v1).'],
    ['Held-out PE vector','متّجه PE للتقييم'],
    ['Same held-out PE vector','متّجه PE نفسه'],
    ['Untrained TabularMLP','TabularMLP غير مدرَّب'],
    ['Trained TabularMLP','TabularMLP مدرَّب'],
    ['Benign','سليم'],
    ['Incorrect','خاطئ'],
    ['Predicted class','الفئة المتوقّعة'],
    ['Matches reference label','يطابق التصنيف المرجعي'],
    ['Does not match reference','لا يطابق التصنيف المرجعي'],
    ['Raw logit','logit الخام'],
    ['Sample BCE loss','خسارة BCE للعيّنة'],
    ['Reference label','التصنيف المرجعي'],
    ['Nonzero features by EMBER group for this sample','الخصائص غير الصفرية حسب مجموعة EMBER لهذه العيّنة'],
    ['Mini-batches','دفعات صغيرة'],
    ['Training epoch','حقبة تدريب'],
    ['Loss & Adam step','الخسارة وخطوة Adam'],
    ['Epoch','الحقبة'],
    ['Train loss','خسارة التدريب'],
    ['Train accuracy','دقة التدريب'],
    ['Eval loss','خسارة التقييم'],
    ['Eval accuracy','دقة التقييم'],
    ['Probe P(malicious)','احتمال العيّنة (ضار)'],
    ['Loss over training epochs','الخسارة عبر حقب التدريب'],
    ['Accuracy & probe P(malicious)','الدقة واحتمال العيّنة (ضار)'],
    ['Faint lines show the full recorded run; the highlighted points mark the playback epoch.','تُظهر الخطوط الباهتة التشغيل المسجّل كاملًا؛ وتُبرز النقاط المحدّدة حقبة التشغيل الحالية.'],
    ['Bars diverge from zero: negative values push toward benign, positive values toward malicious; scale is relative to the largest |attribution| shown.','تنحرف الأشرطة عن الصفر: القيم السالبة تدفع نحو «غير ضار»، والموجبة نحو «ضار»؛ والمقياس نسبي إلى أكبر |attribution| معروض.'],
    ['Before training','قبل التدريب'],
    ['After training','بعد التدريب'],
    ['Shift (After − Before)','التغيّر (بعد − قبل)'],
    ['Group attribution share (input × gradient)','حصّة الإسناد لكل مجموعة (input × gradient)'],
    ['Top 10 features by |input × gradient|','أهم 10 خصائص حسب |input × gradient|'],
    ['Scrollable feature attribution table','جدول إسناد الخصائص القابل للتمرير'],
    ['Index','الفهرس'],
    ['Feature name','اسم الخاصية'],
    ['Raw','الخام'],
    ['Std','المعياري'],
    ['Attribution','الإسناد'],
    ['Data source','مصدر البيانات'],
    ['Source file','الملف المصدر'],
    ['Records scanned','السجلات المفحوصة'],
    ['Model class','فئة النموذج'],
    ['Architecture','المعمارية'],
    ['Parameters','المعاملات'],
    ['Seed / Optimizer','البذرة / المحسّن'],
    ['Probe SHA-256','SHA-256 للعيّنة'],
    ['Generated at','وقت التوليد'],
    ['ARSM · Defense evaluation','ARSM · تقييم الدفاع'],
    ['ARSM / Defense evaluation','ARSM / تقييم الدفاع'],
    ['Locked Phase 2 defense evaluations comparing baseline and hardened models across clean, replayed, and adaptive attacks.','تقييمات دفاعات المرحلة الثانية المقفلة لمقارنة النموذج الأساسي والنموذج المعزَّز عبر الهجمات المعادة والتكيّفية.'],
    ['Measured Phase 2 defense comparisons under the locked 256-row operating-validation protocol. Replayed Phase 1 inputs and fresh adaptive attacks are always separated.','مقارنات دفاعات المرحلة الثانية المقاسة وفق بروتوكول التحقق التشغيلي المقفل (256 عينة). وتُفصل المدخلات المعادة من المرحلة الأولى دائمًا عن الهجمات التكيّفية الجديدة.'],
    ['Loading defense evaluations…','جارٍ تحميل تقييمات الدفاع…'],
    ['Defense snapshot','لقطة تقييم الدفاع'],
    ['Provenance and gate status','المصدر وحالة البوابة'],
    ['Locked protocol summary','ملخص البروتوكول المقفل'],
    ['Replayed vs adaptive policy-constrained attacks','الهجمات المعادة مقابل التكيّفية المقيّدة بالسياسة'],
    ['Diagnostic unconstrained L∞ stress check','اختبار إجهاد تشخيصي غير مقيّد وفق L∞'],
    ['Training metadata','بيانات التدريب'],
    ['Per-epoch training history','سجل التدريب لكل دورة'],
    ['Measured robustness figure','رسم المتانة المقاسة'],
    ['Evaluation protocol and interpretation limits','بروتوكول التقييم وحدود التفسير'],
    ['Phase 2 evaluation protocol','بروتوكول تقييم المرحلة الثانية'],
    ['Sprint 9 report','تقرير المرحلة 9'],
    ['Sprint 10 / M3 report','تقرير المرحلة 10 / M3'],
    ['Diverse 3-model ensemble: votes vs probabilities','مجموعة متنوّعة من 3 نماذج: الأصوات مقابل الاحتمالات'],
    ['3×3 intra-ensemble transferability matrix','مصفوفة الانتقال داخل المجموعة (3×3)'],
    ['Defensive distillation: temperature and CW-L2 diagnostic','التقطير الدفاعي: درجة الحرارة وتشخيص CW-L2'],
    ['Input-gradient L2 norm statistics (vanishing-gradient check)','إحصاءات معيار L2 لتدرّج المدخلات (فحص تلاشي التدرّج)'],
    ['Diagnostic unconstrained logit-margin CW-L2 probe','فحص CW-L2 تشخيصي غير مقيّد في فضاء logits'],
    ['n/a (non-differentiable)','غير متاح (غير قابل للاشتقاق)'],
    ['Policy-constrained PGD-10 (ε=0.10)','PGD-10 مقيّد بالسياسة (ε=0.10)'],
    ['Diagnostic unconstrained PGD-10 (ε=0.10)','PGD-10 تشخيصي غير مقيّد (ε=0.10)'],
    ['Diagnostic unconstrained FGSM (ε=0.10)','FGSM تشخيصي غير مقيّد (ε=0.10)'],
    ['Ensemble members trained on distinct EMBER train subsets','أعضاء المجموعة المدرَّبون على مجموعات فرعية مختلفة من تدريب EMBER'],
    ['Replayed (Phase 1)','معاد (المرحلة الأولى)'],
    ['Adaptive (fresh)','تكيّفي (جديد)'],
    ['Held-out CW-L2','CW-L2 محتجز'],
    ['Unconstrained L∞ stress','إجهاد L∞ غير مقيّد'],
    ['No completed defense evaluations recorded yet. Pending Sprint 9 pipeline run.','لا توجد تقييمات دفاعية مكتملة مسجّلة بعد. بانتظار تشغيل خط أنابيب المرحلة 9.'],
    ['Could not load defense results. Use refresh to retry. ','تعذّر تحميل نتائج الدفاعات. استخدم التحديث لإعادة المحاولة. '],
    ['Candidate / exploratory (M1 blocked < 93% freeze gate)','مرشّح / استكشافي (بوابة M1 محجوبة دون 93%)'],
  ];
  const escapeRegex = s => s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  const converters = new Map();
  const pluralRules = new Map();
  function formatCount(count, forms, lang = 'en') {
    const n = Number(count);
    if (!pluralRules.has(lang)) {
      pluralRules.set(lang, typeof Intl !== 'undefined' && Intl.PluralRules
        ? new Intl.PluralRules(lang)
        : null);
    }
    const rules = pluralRules.get(lang);
    const category = rules ? rules.select(n) : (n === 1 ? 'one' : 'other');
    const template = forms[category] ?? forms.other ?? String(n);
    return template.replaceAll('{n}', String(n));
  }
  function formatTime(date = new Date(), lang = 'en') {
    if (typeof Intl === 'undefined' || !Intl.DateTimeFormat) {
      return new Date(date).toLocaleTimeString();
    }
    const localeTag = lang === 'ar' ? 'ar-EG-u-nu-latn' : 'en-US';
    return new Intl.DateTimeFormat(localeTag, {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    }).format(date instanceof Date ? date : new Date(date));
  }
  function translate(text, language) {
    if (!converters.has(language)) {
      const from = language === 'ar' ? 0 : 1, to = 1-from, map = new Map();
      copy.forEach(pair => { if (!map.has(pair[from])) map.set(pair[from],pair[to]); });
      const patterns = [...map.keys()].sort((a,b)=>b.length-a.length).map(key =>
        `${/^[A-Za-z0-9]/.test(key) ? '(?<![A-Za-z0-9_])' : ''}${escapeRegex(key)}${/[A-Za-z0-9]$/.test(key) ? '(?![A-Za-z0-9_-])' : ''}`);
      converters.set(language,{map,pattern:new RegExp(patterns.join('|'),'g')});
    }
    const {map,pattern} = converters.get(language);
    return text.replace(pattern, match => map.get(match));
  }
  // Keep formatted numbers in one directional run, and group multi-word English
  // scientific terms so bidi ordering cannot separate or reverse their words.
  const latinPhrases = [
    'adversarial evaluation',
    'adversarial examples',
    'adversarial attacks',
    'attack success rate',
    'adversarial example',
    'adversarial attack',
    'adversarial tests',
    'frozen benchmark',
    'frozen baseline',
    'frozen model',
    'feature space',
    'freeze gate',
    'transfer learning',
  ];
  const latinRun = new RegExp(
    `(${latinPhrases.map(escapeRegex).join('|')})|([A-Za-z0-9](?:[A-Za-z0-9_.,:/+%∞⁻⁶–-]*[A-Za-z0-9%∞⁻⁶])?)`,
    'gi'
  );
  const isolate = text =>
    text.replace(latinRun, (_, phrase, token) => `\u2066${phrase || token}\u2069`);
  if (typeof module !== 'undefined') module.exports = {translate, isolate, copy, formatCount, formatTime};
  if (typeof document === 'undefined') return;
  let language = 'en';
  try { if (localStorage.getItem('arsm-language') === 'ar') language = 'ar'; } catch (_) { /* Session-only choice. */ }
  const originals = new WeakMap(), attributeOriginals = new WeakMap();
  const originalTitle = document.title;
  const switcher = document.createElement('div');
  switcher.className = 'language-switch';
  switcher.setAttribute('role','group');
  switcher.setAttribute('aria-label','Interface language');
  for (const [code, text] of [['en', 'English'], ['ar', 'العربية']]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.setAttribute('data-language', code);
    button.setAttribute('lang', code);
    button.textContent = text;
    switcher.append(button);
  }
  document.querySelector('header').append(switcher);
  let skip = document.querySelector('.skip-link');
  if (!skip) {
    skip = document.createElement('a');
    skip.className = 'skip-link'; skip.href = '#main-content'; skip.textContent = 'Skip to content';
    document.body.prepend(skip);
  }
  const main = document.querySelector('main');
  if (main) { main.id = 'main-content'; main.tabIndex = -1; }
  const printOpened = new Set();
  window.addEventListener?.('beforeprint', () => {
    if (!main) return;
    Array.from(main.querySelectorAll?.('details:not([open])') || []).forEach(details => {
      printOpened.add(details);
      details.open = true;
    });
  });
  window.addEventListener?.('afterprint', () => {
    printOpened.forEach(details => { details.open = false; });
    printOpened.clear();
  });
  function apply() {
    document.documentElement.lang = language;
    document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr';
    document.title = translate(originalTitle,language);
    // Translating an option's label must never change the value sent to the API.
    document.querySelectorAll('option:not([value])').forEach(option => { option.value = option.textContent; });
    // Only <pre> blocks marked with data-ui-copy contain translatable status prose.
    const walker = document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    let node;
    while ((node=walker.nextNode())) {
      if (!node.textContent.trim() || node.parentElement.closest('script,style,code,.language-switch,[data-release],[data-evidence],pre:not([data-ui-copy])')) continue;
      let record = originals.get(node);
      if (!record || node.textContent !== record.rendered) record = {original:node.textContent};
      record.rendered = translate(record.original,language);
      if (language === 'ar' && !node.parentElement.closest('[dir="ltr"],bdi')) {
        record.rendered = isolate(record.rendered);
      }
      originals.set(node,record);
      if (node.textContent !== record.rendered) node.textContent = record.rendered;
    }
    document.querySelectorAll('[aria-label],[title],[placeholder],[alt],meta[name="description"]').forEach(element => {
      const records = attributeOriginals.get(element) || {};
      for (const name of ['aria-label','title','placeholder','alt','content']) {
        if (name === 'content' && !element.matches('meta[name="description"]')) continue;
        if (!element.hasAttribute(name)) continue;
        let record = records[name];
        const value = element.getAttribute(name);
        if (!record || value !== record.rendered) record = {original:value};
        record.rendered = translate(record.original,language);
        records[name] = record;
        if (value !== record.rendered) element.setAttribute(name,record.rendered);
      }
      attributeOriginals.set(element,records);
    });
    document.querySelectorAll('.table-wrap').forEach(element => {
      element.tabIndex = 0;
      element.setAttribute('role','region');
      if (!element.hasAttribute('aria-label')) element.setAttribute('aria-label',translate('Scrollable evidence table',language));
      element.querySelectorAll('thead th:not([scope])').forEach(th => th.setAttribute('scope','col'));
      const table = element.querySelector('table');
      if (table && !table.querySelector('caption')) {
        const caption = document.createElement('caption');
        caption.textContent = 'Data table';
        table.prepend(caption);
      }
      if (!element.previousElementSibling?.classList.contains('scroll-hint')) {
        const hint = document.createElement('p');
        hint.className = 'scroll-hint';
        hint.textContent = 'Scroll the table horizontally to view all columns.';
        element.before(hint);
      }
    });
    // Scrollable code and evidence blocks must be reachable by keyboard users.
    document.querySelectorAll('pre:not([tabindex])').forEach(element => { element.tabIndex = 0; });
    // Screen readers should retain the source language for unlocalized evidence.
    document.querySelectorAll('code,pre,[data-release],[data-evidence]').forEach(element => {
      if (element.matches('pre[data-ui-copy]')) element.removeAttribute('lang');
      else element.lang = 'en';
    });
    document.querySelectorAll('nav button[data-page]').forEach(button => {
      button.setAttribute('aria-current',button.classList.contains('active') ? 'page' : 'false');
    });
    switcher.querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed',String(button.dataset.language===language)));
  }
  switcher.querySelectorAll('button').forEach(button => button.onclick = () => {
    language = button.dataset.language;
    try { localStorage.setItem('arsm-language',language); } catch (_) { /* Keep session choice. */ }
    apply();
    document.dispatchEvent(new Event('arsm-language'));
  });
  let scheduled=false;
  new MutationObserver(() => {
    if (scheduled) return;
    scheduled=true;
    queueMicrotask(() => { scheduled=false; apply(); });
  }).observe(document.body,{subtree:true,childList:true,characterData:true});
  window.ARSM = Object.freeze({
    translate: (text, target = language) => translate(text, target),
    formatCount: (count, forms, target = language) => formatCount(count, forms, target),
    formatTime: (date, target = language) => formatTime(date, target),
    getLanguage: () => language,
    localize: apply,
  });
  apply();
})();

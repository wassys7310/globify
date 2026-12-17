| Area | Route | Methods | Endpoint | Who | Template |
|---|---|---|---|---|---|
| main | / | GET | main.index | Public | public/index.html |
| main | /about | GET | main.about | Public | public/about.html |
| account | /account/ | GET,POST | account.settings | Signed in | account/settings.html |
| account | /account/password | GET,POST | account.password | Signed in | account/password.html |
| account | /account/sign-out-everywhere | POST | account.sign_out_everywhere | Signed in | (redirect / JSON / file) |
| admin | /admin/analytics | GET | admin.analytics_page | Admin | admin/analytics.html |
| admin | /admin/applications | GET | admin.applications | Admin | admin/applications.html |
| admin | /admin/appointments | GET | admin.appointments | Admin | admin/appointments.html |
| admin | /admin/appointments/<int:appointment_id>/cancel | POST | admin.appointment_cancel | Admin | (redirect / JSON / file) |
| admin | /admin/arrival | GET | admin.arrival_center | Admin | admin/arrival_center.html |
| admin | /admin/arrival/<key>/<int:item_id>/status | POST | admin.arrival_status | Admin | (redirect / JSON / file) |
| admin | /admin/arrival/preview | GET | admin.arrival_preview | Admin | admin/arrival_preview.html |
| admin | /admin/arrival_airports | GET | admin.arrival_airports | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_airports/<int:item_id>/delete | POST | admin.arrival_airports_delete | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_airports/<int:item_id>/edit | GET,POST | admin.arrival_airports_edit | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_airports/<int:item_id>/verify | POST | admin.arrival_airports_verify | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_airports/new | GET,POST | admin.arrival_airports_new | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_guides | GET | admin.arrival_guides | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_guides/<int:item_id>/delete | POST | admin.arrival_guides_delete | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_guides/<int:item_id>/edit | GET,POST | admin.arrival_guides_edit | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_guides/<int:item_id>/verify | POST | admin.arrival_guides_verify | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_guides/new | GET,POST | admin.arrival_guides_new | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_items | GET | admin.arrival_items | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_items/<int:item_id>/delete | POST | admin.arrival_items_delete | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_items/<int:item_id>/edit | GET,POST | admin.arrival_items_edit | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_items/<int:item_id>/verify | POST | admin.arrival_items_verify | Admin | (redirect / JSON / file) |
| admin | /admin/arrival_items/new | GET,POST | admin.arrival_items_new | Admin | (redirect / JSON / file) |
| admin | /admin/articles | GET | admin.articles | Admin | (redirect / JSON / file) |
| admin | /admin/articles/<int:item_id>/delete | POST | admin.articles_delete | Admin | (redirect / JSON / file) |
| admin | /admin/articles/<int:item_id>/edit | GET,POST | admin.articles_edit | Admin | (redirect / JSON / file) |
| admin | /admin/articles/<int:item_id>/publish | POST | admin.articles_publish | Admin | (redirect / JSON / file) |
| admin | /admin/articles/new | GET,POST | admin.articles_new | Admin | (redirect / JSON / file) |
| admin | /admin/audit-logs | GET | admin.audit_logs | Admin | admin/audit_logs.html |
| admin | /admin/catalogue-data | GET | admin.catalogue_data | Admin | admin/catalogue_data.html |
| admin | /admin/contact | GET | admin.contact_messages | Admin | admin/contact.html |
| admin | /admin/contact/<int:message_id>/status | POST | admin.contact_status | Admin | (redirect / JSON / file) |
| admin | /admin/content | GET | admin.content | Admin | admin/content.html |
| admin | /admin/cost_figures | GET | admin.cost_figures | Admin | (redirect / JSON / file) |
| admin | /admin/cost_figures/<int:item_id>/delete | POST | admin.cost_figures_delete | Admin | (redirect / JSON / file) |
| admin | /admin/cost_figures/<int:item_id>/edit | GET,POST | admin.cost_figures_edit | Admin | (redirect / JSON / file) |
| admin | /admin/cost_figures/<int:item_id>/verify | POST | admin.cost_figures_verify | Admin | (redirect / JSON / file) |
| admin | /admin/cost_figures/new | GET,POST | admin.cost_figures_new | Admin | (redirect / JSON / file) |
| admin | /admin/countries | GET | admin.countries | Admin | (redirect / JSON / file) |
| admin | /admin/countries/<int:item_id>/delete | POST | admin.countries_delete | Admin | (redirect / JSON / file) |
| admin | /admin/countries/<int:item_id>/edit | GET,POST | admin.countries_edit | Admin | (redirect / JSON / file) |
| admin | /admin/countries/<int:item_id>/verify | POST | admin.countries_verify | Admin | (redirect / JSON / file) |
| admin | /admin/countries/new | GET,POST | admin.countries_new | Admin | (redirect / JSON / file) |
| admin | /admin/country_info | GET | admin.country_info | Admin | (redirect / JSON / file) |
| admin | /admin/country_info/<int:item_id>/delete | POST | admin.country_info_delete | Admin | (redirect / JSON / file) |
| admin | /admin/country_info/<int:item_id>/edit | GET,POST | admin.country_info_edit | Admin | (redirect / JSON / file) |
| admin | /admin/country_info/<int:item_id>/verify | POST | admin.country_info_verify | Admin | (redirect / JSON / file) |
| admin | /admin/country_info/new | GET,POST | admin.country_info_new | Admin | (redirect / JSON / file) |
| admin | /admin/dashboard | GET | admin.dashboard | Admin | admin/dashboard.html |
| admin | /admin/deadline-center | GET | admin.deadline_center | Admin | admin/deadline_center.html |
| admin | /admin/deadline-center/<source>/<int:item_id>/status | POST | admin.deadline_status | Admin | (redirect / JSON / file) |
| admin | /admin/deadline-center/disable-expired | POST | admin.deadline_disable_expired | Admin | (redirect / JSON / file) |
| admin | /admin/deadlines | GET | admin.deadlines | Admin | (redirect / JSON / file) |
| admin | /admin/deadlines/<int:item_id>/delete | POST | admin.deadlines_delete | Admin | (redirect / JSON / file) |
| admin | /admin/deadlines/<int:item_id>/edit | GET,POST | admin.deadlines_edit | Admin | (redirect / JSON / file) |
| admin | /admin/deadlines/<int:item_id>/verify | POST | admin.deadlines_verify | Admin | (redirect / JSON / file) |
| admin | /admin/deadlines/new | GET,POST | admin.deadlines_new | Admin | (redirect / JSON / file) |
| admin | /admin/documents | GET | admin.documents | Admin | admin/documents.html |
| admin | /admin/documents/<int:document_id> | GET | admin.document_detail | Admin | admin/document_detail.html |
| admin | /admin/documents/<int:document_id>/review | POST | admin.document_review | Admin | (redirect / JSON / file) |
| admin | /admin/experts | GET | admin.experts | Admin | admin/experts.html |
| admin | /admin/experts/<int:user_id> | GET,POST | admin.expert_edit | Admin | admin/expert_edit.html |
| admin | /admin/faqs | GET | admin.faqs | Admin | (redirect / JSON / file) |
| admin | /admin/faqs/<int:item_id>/delete | POST | admin.faqs_delete | Admin | (redirect / JSON / file) |
| admin | /admin/faqs/<int:item_id>/edit | GET,POST | admin.faqs_edit | Admin | (redirect / JSON / file) |
| admin | /admin/faqs/<int:item_id>/publish | POST | admin.faqs_publish | Admin | (redirect / JSON / file) |
| admin | /admin/faqs/new | GET,POST | admin.faqs_new | Admin | (redirect / JSON / file) |
| admin | /admin/notifications | GET,POST | admin.notifications | Admin | admin/notifications.html |
| admin | /admin/program_info | GET | admin.program_info | Admin | (redirect / JSON / file) |
| admin | /admin/program_info/<int:item_id>/delete | POST | admin.program_info_delete | Admin | (redirect / JSON / file) |
| admin | /admin/program_info/<int:item_id>/edit | GET,POST | admin.program_info_edit | Admin | (redirect / JSON / file) |
| admin | /admin/program_info/<int:item_id>/verify | POST | admin.program_info_verify | Admin | (redirect / JSON / file) |
| admin | /admin/program_info/new | GET,POST | admin.program_info_new | Admin | (redirect / JSON / file) |
| admin | /admin/programs | GET | admin.programs | Admin | (redirect / JSON / file) |
| admin | /admin/programs/<int:item_id>/delete | POST | admin.programs_delete | Admin | (redirect / JSON / file) |
| admin | /admin/programs/<int:item_id>/edit | GET,POST | admin.programs_edit | Admin | (redirect / JSON / file) |
| admin | /admin/programs/<int:item_id>/verify | POST | admin.programs_verify | Admin | (redirect / JSON / file) |
| admin | /admin/programs/new | GET,POST | admin.programs_new | Admin | (redirect / JSON / file) |
| admin | /admin/reports | GET | admin.reports | Admin | admin/reports.html |
| admin | /admin/reports/<key>.csv | GET | admin.report_download | Admin | (redirect / JSON / file) |
| admin | /admin/requirements | GET | admin.requirements | Admin | (redirect / JSON / file) |
| admin | /admin/requirements/<int:item_id>/delete | POST | admin.requirements_delete | Admin | (redirect / JSON / file) |
| admin | /admin/requirements/<int:item_id>/edit | GET,POST | admin.requirements_edit | Admin | (redirect / JSON / file) |
| admin | /admin/requirements/<int:item_id>/verify | POST | admin.requirements_verify | Admin | (redirect / JSON / file) |
| admin | /admin/requirements/new | GET,POST | admin.requirements_new | Admin | (redirect / JSON / file) |
| admin | /admin/roles | GET | admin.roles | Admin | admin/roles.html |
| admin | /admin/scholarship_benefits | GET | admin.scholarship_benefits | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_benefits/<int:item_id>/delete | POST | admin.scholarship_benefits_delete | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_benefits/<int:item_id>/edit | GET,POST | admin.scholarship_benefits_edit | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_benefits/<int:item_id>/verify | POST | admin.scholarship_benefits_verify | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_benefits/new | GET,POST | admin.scholarship_benefits_new | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_criteria | GET | admin.scholarship_criteria | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_criteria/<int:item_id>/delete | POST | admin.scholarship_criteria_delete | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_criteria/<int:item_id>/edit | GET,POST | admin.scholarship_criteria_edit | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_criteria/<int:item_id>/verify | POST | admin.scholarship_criteria_verify | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_criteria/new | GET,POST | admin.scholarship_criteria_new | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_deadlines | GET | admin.scholarship_deadlines | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_deadlines/<int:item_id>/delete | POST | admin.scholarship_deadlines_delete | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_deadlines/<int:item_id>/edit | GET,POST | admin.scholarship_deadlines_edit | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_deadlines/<int:item_id>/verify | POST | admin.scholarship_deadlines_verify | Admin | (redirect / JSON / file) |
| admin | /admin/scholarship_deadlines/new | GET,POST | admin.scholarship_deadlines_new | Admin | (redirect / JSON / file) |
| admin | /admin/scholarships | GET | admin.scholarships | Admin | (redirect / JSON / file) |
| admin | /admin/scholarships/<int:item_id>/delete | POST | admin.scholarships_delete | Admin | (redirect / JSON / file) |
| admin | /admin/scholarships/<int:item_id>/edit | GET,POST | admin.scholarships_edit | Admin | (redirect / JSON / file) |
| admin | /admin/scholarships/<int:item_id>/verify | POST | admin.scholarships_verify | Admin | (redirect / JSON / file) |
| admin | /admin/scholarships/new | GET,POST | admin.scholarships_new | Admin | (redirect / JSON / file) |
| admin | /admin/settings | GET,POST | admin.settings | Admin | admin/settings.html |
| admin | /admin/students | GET | admin.students | Admin | admin/students.html |
| admin | /admin/students/<int:student_id> | GET | admin.student_detail | Admin | admin/student_detail.html |
| admin | /admin/students/<int:student_id>/assign | POST | admin.assign_expert | Admin | (redirect / JSON / file) |
| admin | /admin/universities | GET | admin.universities | Admin | (redirect / JSON / file) |
| admin | /admin/universities/<int:item_id>/delete | POST | admin.universities_delete | Admin | (redirect / JSON / file) |
| admin | /admin/universities/<int:item_id>/edit | GET,POST | admin.universities_edit | Admin | (redirect / JSON / file) |
| admin | /admin/universities/<int:item_id>/verify | POST | admin.universities_verify | Admin | (redirect / JSON / file) |
| admin | /admin/universities/new | GET,POST | admin.universities_new | Admin | (redirect / JSON / file) |
| admin | /admin/university_deadlines | GET | admin.university_deadlines | Admin | (redirect / JSON / file) |
| admin | /admin/university_deadlines/<int:item_id>/delete | POST | admin.university_deadlines_delete | Admin | (redirect / JSON / file) |
| admin | /admin/university_deadlines/<int:item_id>/edit | GET,POST | admin.university_deadlines_edit | Admin | (redirect / JSON / file) |
| admin | /admin/university_deadlines/<int:item_id>/verify | POST | admin.university_deadlines_verify | Admin | (redirect / JSON / file) |
| admin | /admin/university_deadlines/new | GET,POST | admin.university_deadlines_new | Admin | (redirect / JSON / file) |
| admin | /admin/university_info | GET | admin.university_info | Admin | (redirect / JSON / file) |
| admin | /admin/university_info/<int:item_id>/delete | POST | admin.university_info_delete | Admin | (redirect / JSON / file) |
| admin | /admin/university_info/<int:item_id>/edit | GET,POST | admin.university_info_edit | Admin | (redirect / JSON / file) |
| admin | /admin/university_info/<int:item_id>/verify | POST | admin.university_info_verify | Admin | (redirect / JSON / file) |
| admin | /admin/university_info/new | GET,POST | admin.university_info_new | Admin | (redirect / JSON / file) |
| admin | /admin/users | GET | admin.users | Admin | admin/users.html |
| admin | /admin/users/<int:user_id> | GET,POST | admin.user_edit | Admin | admin/user_edit.html |
| admin | /admin/users/<int:user_id>/password | POST | admin.user_password | Admin | (redirect / JSON / file) |
| admin | /admin/users/new | GET,POST | admin.user_new | Admin | admin/user_new.html |
| admin | /admin/visa | GET | admin.visa_center | Admin | admin/visa_center.html |
| admin | /admin/visa/<key>/<int:item_id>/status | POST | admin.visa_status | Admin | (redirect / JSON / file) |
| admin | /admin/visa/preview | GET | admin.visa_preview | Admin | admin/visa_preview.html |
| admin | /admin/visa_categories | GET | admin.visa_categories | Admin | (redirect / JSON / file) |
| admin | /admin/visa_categories/<int:item_id>/delete | POST | admin.visa_categories_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_categories/<int:item_id>/edit | GET,POST | admin.visa_categories_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_categories/<int:item_id>/verify | POST | admin.visa_categories_verify | Admin | (redirect / JSON / file) |
| admin | /admin/visa_categories/new | GET,POST | admin.visa_categories_new | Admin | (redirect / JSON / file) |
| admin | /admin/visa_documents | GET | admin.visa_documents | Admin | (redirect / JSON / file) |
| admin | /admin/visa_documents/<int:item_id>/delete | POST | admin.visa_documents_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_documents/<int:item_id>/edit | GET,POST | admin.visa_documents_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_documents/<int:item_id>/verify | POST | admin.visa_documents_verify | Admin | (redirect / JSON / file) |
| admin | /admin/visa_documents/new | GET,POST | admin.visa_documents_new | Admin | (redirect / JSON / file) |
| admin | /admin/visa_finances | GET | admin.visa_finances | Admin | (redirect / JSON / file) |
| admin | /admin/visa_finances/<int:item_id>/delete | POST | admin.visa_finances_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_finances/<int:item_id>/edit | GET,POST | admin.visa_finances_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_finances/<int:item_id>/verify | POST | admin.visa_finances_verify | Admin | (redirect / JSON / file) |
| admin | /admin/visa_finances/new | GET,POST | admin.visa_finances_new | Admin | (redirect / JSON / file) |
| admin | /admin/visa_nationalities | GET | admin.visa_nationalities | Admin | (redirect / JSON / file) |
| admin | /admin/visa_nationalities/<int:item_id>/delete | POST | admin.visa_nationalities_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_nationalities/<int:item_id>/edit | GET,POST | admin.visa_nationalities_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_nationalities/new | GET,POST | admin.visa_nationalities_new | Admin | (redirect / JSON / file) |
| admin | /admin/visa_questions | GET | admin.visa_questions | Admin | (redirect / JSON / file) |
| admin | /admin/visa_questions/<int:item_id>/delete | POST | admin.visa_questions_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_questions/<int:item_id>/edit | GET,POST | admin.visa_questions_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_questions/<int:item_id>/publish | POST | admin.visa_questions_publish | Admin | (redirect / JSON / file) |
| admin | /admin/visa_questions/new | GET,POST | admin.visa_questions_new | Admin | (redirect / JSON / file) |
| admin | /admin/visa_routes | GET | admin.visa_routes | Admin | (redirect / JSON / file) |
| admin | /admin/visa_routes/<int:item_id>/delete | POST | admin.visa_routes_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_routes/<int:item_id>/edit | GET,POST | admin.visa_routes_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_routes/<int:item_id>/verify | POST | admin.visa_routes_verify | Admin | (redirect / JSON / file) |
| admin | /admin/visa_routes/new | GET,POST | admin.visa_routes_new | Admin | (redirect / JSON / file) |
| admin | /admin/visa_rules | GET | admin.visa_rules | Admin | (redirect / JSON / file) |
| admin | /admin/visa_rules/<int:item_id>/delete | POST | admin.visa_rules_delete | Admin | (redirect / JSON / file) |
| admin | /admin/visa_rules/<int:item_id>/edit | GET,POST | admin.visa_rules_edit | Admin | (redirect / JSON / file) |
| admin | /admin/visa_rules/<int:item_id>/verify | POST | admin.visa_rules_verify | Admin | (redirect / JSON / file) |
| admin | /admin/visa_rules/new | GET,POST | admin.visa_rules_new | Admin | (redirect / JSON / file) |
| main | /api/search/suggest | GET | main.search_suggest | Public | (redirect / JSON / file) |
| main | /application-checklist | GET | main.checklist | Public | public/checklist.html |
| main | /contact | GET,POST | main.contact | Public | public/contact.html |
| main | /cookies | GET | main.cookies | Public | public/legal.html |
| main | /cost-calculator | GET | main.cost_calculator | Public | partials/_budget_results.html, public/cost_calculator.html |
| main | /cost-calculator/compare | GET | main.cost_compare | Public | public/cost_compare.html |
| main | /cost-calculator/options | GET | main.cost_options | Public | (redirect / JSON / file) |
| main | /dashboard | GET | main.dashboard | Signed in | (redirect / JSON / file) |
| main | /destinations | GET | main.destinations | Public | public/destinations.html |
| main | /destinations/<slug> | GET | main.country | Public | public/country.html |
| files | /documents/<int:document_id>/download | GET | files.download | Signed in | (redirect / JSON / file) |
| files | /documents/<int:document_id>/view | GET | files.view | Signed in | (redirect / JSON / file) |
| expert | /expert/applications | GET | expert.applications | Expert | expert/applications.html |
| expert | /expert/appointments | GET | expert.appointments | Expert | expert/appointments.html |
| expert | /expert/appointments/<int:appointment_id>/<action> | POST | expert.appointment_action | Expert | (redirect / JSON / file) |
| expert | /expert/availability | POST | expert.availability | Expert | (redirect / JSON / file) |
| expert | /expert/dashboard | GET | expert.dashboard | Expert | expert/dashboard.html |
| expert | /expert/documents/<int:document_id> | GET | expert.document_detail | Expert | expert/document_detail.html |
| expert | /expert/documents/<int:document_id>/review | POST | expert.document_review | Expert | (redirect / JSON / file) |
| expert | /expert/messages | GET,POST | expert.messages | Expert | (redirect / JSON / file) |
| expert | /expert/messages/poll | GET | expert.messages_poll | Expert | (redirect / JSON / file) |
| expert | /expert/notes | GET | expert.notes | Expert | expert/notes.html |
| expert | /expert/notes/<int:note_id>/delete | POST | expert.note_delete | Expert | (redirect / JSON / file) |
| expert | /expert/profile | GET,POST | expert.profile | Expert | expert/profile.html |
| expert | /expert/reviews | GET | expert.reviews | Expert | expert/reviews.html |
| expert | /expert/students | GET | expert.students | Expert | expert/students.html |
| expert | /expert/students/<int:student_id> | GET | expert.student_detail | Expert | expert/student_detail.html |
| expert | /expert/students/<int:student_id>/notes | POST | expert.note_create | Expert | (redirect / JSON / file) |
| expert | /expert/tasks | GET,POST | expert.tasks | Expert | expert/tasks.html |
| expert | /expert/tasks/<int:task_id>/delete | POST | expert.task_delete | Expert | (redirect / JSON / file) |
| expert | /expert/tasks/<int:task_id>/status | POST | expert.task_status | Expert | (redirect / JSON / file) |
| main | /experts | GET | main.experts | Public | public/experts.html |
| main | /faqs | GET | main.faqs | Public | public/faqs.html |
| finder | /finder/ | GET,POST | finder.index | Public | finder/index.html |
| finder | /finder/forget | POST | finder.forget | Public | (redirect / JSON / file) |
| finder | /finder/results | GET | finder.results | Public | finder/results.html |
| finder | /finder/save | POST | finder.save | Public | (redirect / JSON / file) |
| main | /guides | GET | main.guides | Public | public/guides.html |
| main | /guides/<slug> | GET | main.guide | Public | public/guide.html |
| main | /health | GET | main.health | Public | (redirect / JSON / file) |
| main | /home | GET | main.home_alias | Public | (redirect / JSON / file) |
| auth | /login | GET,POST | auth.login | Public | auth/login.html |
| auth | /logout | POST | auth.logout | Public | (redirect / JSON / file) |
| notifications | /notifications/ | GET | notifications.index | Signed in | notifications/index.html |
| notifications | /notifications/<int:notification_id>/delete | POST | notifications.delete | Signed in | (redirect / JSON / file) |
| notifications | /notifications/<int:notification_id>/open | GET | notifications.open | Signed in | (redirect / JSON / file) |
| notifications | /notifications/<int:notification_id>/read | POST | notifications.mark_read | Signed in | (redirect / JSON / file) |
| notifications | /notifications/api/summary | GET | notifications.summary | Signed in | (redirect / JSON / file) |
| notifications | /notifications/read-all | POST | notifications.mark_all_read | Signed in | (redirect / JSON / file) |
| main | /privacy | GET | main.privacy | Public | public/legal.html |
| programs | /programs/ | GET | programs.index | Public | programs/index.html |
| programs | /programs/<int:program_id> | GET | programs.detail | Public | programs/detail.html |
| auth | /register | GET,POST | auth.register | Public | auth/register.html, auth/register_closed.html |
| scholarships | /scholarships/ | GET | scholarships.index | Public | scholarships/index.html |
| scholarships | /scholarships/<int:scholarship_id> | GET | scholarships.detail | Public | scholarships/detail.html |
| main | /search | GET | main.search | Public | public/search.html |
| student | /student/applications | GET | student.applications | Student | student/applications.html |
| student | /student/applications/<int:application_id> | GET,POST | student.application_detail | Student | student/application_detail.html |
| student | /student/applications/<int:application_id>/delete | POST | student.application_delete | Student | (redirect / JSON / file) |
| student | /student/applications/new | POST | student.application_create | Student | (redirect / JSON / file) |
| student | /student/appointments | GET,POST | student.appointments | Student | student/appointments.html |
| student | /student/appointments/<int:appointment_id>/cancel | POST | student.appointment_cancel | Student | (redirect / JSON / file) |
| student | /student/appointments/<int:appointment_id>/move | POST | student.appointment_move | Student | (redirect / JSON / file) |
| student | /student/arrival | GET | student.arrival | Student | student/arrival/index.html, student/arrival/start.html |
| student | /student/arrival/<int:plan_id>/<any(flights, stays, links, contacts):kind>/<int:row_id>/delete | POST | student.arrival_row_delete | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/accommodation | GET | student.arrival_accommodation | Student | student/arrival/accommodation.html |
| student | /student/arrival/<int:plan_id>/accommodation/<int:row_id> | GET,POST | student.arrival_stay_edit | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/accommodation/new | GET,POST | student.arrival_stay_new | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/checklist | GET | student.arrival_checklist | Student | student/arrival/checklist.html |
| student | /student/arrival/<int:plan_id>/contacts | POST | student.arrival_contact_add | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/delete | POST | student.arrival_plan_delete | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/details | GET,POST | student.arrival_plan | Student | student/arrival/plan.html |
| student | /student/arrival/<int:plan_id>/first-30-days | GET | student.arrival_planner | Student | student/arrival/planner.html |
| student | /student/arrival/<int:plan_id>/flights/<int:row_id> | GET,POST | student.arrival_flight_edit | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/flights/new | GET,POST | student.arrival_flight_new | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/guide/<key> | GET | student.arrival_guide | Student | student/arrival/guide.html |
| student | /student/arrival/<int:plan_id>/links/<key> | POST | student.arrival_link_add | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/tasks | POST | student.arrival_task_add | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/tasks/<key>/delete | POST | student.arrival_task_delete | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/tasks/<key>/edit | POST | student.arrival_task_edit | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/tasks/<key>/status | POST | student.arrival_task_status | Student | (redirect / JSON / file) |
| student | /student/arrival/<int:plan_id>/travel | GET | student.arrival_travel | Student | student/arrival/travel.html |
| student | /student/arrival/emergency | GET | student.arrival_emergency | Student | student/arrival/emergency.html |
| student | /student/arrival/plans | POST | student.arrival_plan_new | Student | (redirect / JSON / file) |
| student | /student/budget | GET | student.budget | Student | (redirect / JSON / file) |
| student | /student/budget/<int:plan_id> | GET | student.budget_plan | Student | (redirect / JSON / file) |
| student | /student/budget/<int:plan_id>/delete | POST | student.budget_delete | Student | (redirect / JSON / file) |
| student | /student/budget/<int:plan_id>/edit | GET | student.budget_edit | Student | (redirect / JSON / file) |
| student | /student/budget/<int:plan_id>/update | POST | student.budget_update | Student | (redirect / JSON / file) |
| student | /student/budget/awards/<int:award_id>/delete | POST | student.budget_award_delete | Student | (redirect / JSON / file) |
| student | /student/budget/awards/<int:award_id>/edit | GET,POST | student.budget_award_edit | Student | (redirect / JSON / file) |
| student | /student/budget/awards/new | GET,POST | student.budget_award_new | Student | (redirect / JSON / file) |
| student | /student/budget/save | POST | student.budget_save | Student | (redirect / JSON / file) |
| student | /student/compare | GET | student.compare | Student | student/compare.html |
| student | /student/dashboard | GET | student.dashboard | Student | student/dashboard.html |
| student | /student/deadlines | GET | student.deadlines | Student | student/deadlines/index.html |
| student | /student/deadlines/calendar | GET | student.deadline_calendar | Student | student/deadlines/calendar.html |
| student | /student/deadlines/item/<source>/<int:item_id> | GET | student.deadline_item | Student | student/deadlines/detail.html |
| student | /student/deadlines/reminders | GET | student.deadline_reminders | Student | student/deadlines/reminders.html |
| student | /student/deadlines/reminders/<int:task_id>/edit | GET,POST | student.deadline_reminder_edit | Student | (redirect / JSON / file) |
| student | /student/deadlines/reminders/new | GET,POST | student.deadline_reminder_new | Student | (redirect / JSON / file) |
| student | /student/deadlines/reminders/settings | POST | student.deadline_settings | Student | (redirect / JSON / file) |
| student | /student/deadlines/timeline | GET | student.deadline_timelines | Student | student/deadlines/timelines.html |
| student | /student/deadlines/timeline/<source>/<int:item_id> | GET,POST | student.deadline_timeline | Student | student/deadlines/timeline.html |
| student | /student/deadlines/timeline/<source>/<int:item_id>/update | POST | student.deadline_timeline_update | Student | (redirect / JSON / file) |
| student | /student/documents | GET,POST | student.documents | Student | student/documents.html |
| student | /student/documents/<int:document_id>/delete | POST | student.document_delete | Student | (redirect / JSON / file) |
| student | /student/documents/<int:document_id>/rename | POST | student.document_rename | Student | (redirect / JSON / file) |
| student | /student/documents/<int:document_id>/replace | POST | student.document_replace | Student | (redirect / JSON / file) |
| student | /student/journey | GET | student.journey | Student | student/journey.html |
| student | /student/messages | GET,POST | student.messages | Student | (redirect / JSON / file) |
| student | /student/messages/poll | GET | student.messages_poll | Student | (redirect / JSON / file) |
| student | /student/next-steps | GET | student.next_steps | Student | student/next_steps.html |
| student | /student/notifications | GET | student.notifications | Student | (redirect / JSON / file) |
| student | /student/profile | GET | student.profile | Student | student/profile.html |
| student | /student/profile/step/<int:step> | GET,POST | student.profile_step | Student | student/profile_step.html |
| student | /student/programs | GET | student.programs | Student | (redirect / JSON / file) |
| student | /student/requirements | GET | student.requirements | Student | student/requirement_checker.html |
| student | /student/requirements/tasks | POST | student.requirement_tasks | Student | (redirect / JSON / file) |
| student | /student/roadmap | GET | student.roadmap | Student | student/roadmap.html |
| student | /student/roadmap/<key> | POST | student.roadmap_step | Student | (redirect / JSON / file) |
| student | /student/scholarships | GET | student.scholarships | Student | (redirect / JSON / file) |
| student | /student/settings | GET | student.settings | Student | (redirect / JSON / file) |
| student | /student/shortlist | GET | student.shortlist | Student | student/shortlist.html |
| student | /student/shortlist/toggle | POST | student.shortlist_toggle | Student | (redirect / JSON / file) |
| student | /student/tasks | GET,POST | student.tasks | Student | student/tasks.html |
| student | /student/tasks/<int:task_id>/delete | POST | student.task_delete | Student | (redirect / JSON / file) |
| student | /student/tasks/<int:task_id>/edit | GET,POST | student.task_edit | Student | student/task_edit.html |
| student | /student/tasks/<int:task_id>/status | POST | student.task_status | Student | (redirect / JSON / file) |
| student | /student/universities | GET | student.universities | Student | (redirect / JSON / file) |
| student | /student/visa | GET | student.visa | Student | student/visa/index.html |
| student | /student/visa/cases | POST | student.visa_case_new | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id> | GET,POST | student.visa_case | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id>/delete | POST | student.visa_case_delete | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id>/details | POST | student.visa_case_details | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id>/documents | GET | student.visa_documents | Student | student/visa/documents.html |
| student | /student/visa/cases/<int:case_id>/documents/<key> | POST | student.visa_document_save | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id>/documents/<key>/delete | POST | student.visa_document_delete | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id>/documents/add | POST | student.visa_document_add | Student | (redirect / JSON / file) |
| student | /student/visa/cases/<int:case_id>/documents/common | POST | student.visa_documents_common | Student | (redirect / JSON / file) |
| student | /student/visa/interview | GET | student.visa_interview | Student | student/visa/interview.html |
| student | /student/visa/interview/<int:question_id> | POST | student.visa_answer | Student | (redirect / JSON / file) |
| student | /student/visa/requirements | GET | student.visa_requirements | Student | student/visa/requirements.html |
| main | /terms | GET | main.terms | Public | public/legal.html |
| universities | /universities/ | GET | universities.index | Public | universities/index.html |
| universities | /universities/<int:university_id> | GET | universities.detail | Public | universities/detail.html |

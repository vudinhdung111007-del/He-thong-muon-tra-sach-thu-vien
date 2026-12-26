# Danh sách test case

Mã test case trong báo cáo (phụ lục B) ứng với hàm test nào. Tìm nhanh: `pytest -k <tên hàm>`.

| Mã | Căn cứ | Tình huống | Hàm test |
| --- | --- | --- | --- |
| TC-01.1 | Bước 2, 3 | Thẻ còn hạn, sinh viên đang giữ 2 sách tham khảo | `test_check_reader_shows_what_is_held_against_the_limits`<br>`test_checking_a_card_shows_what_the_desk_needs` |
| TC-01.2 | 1a | Mã bạn đọc không có trong hệ thống | `test_unknown_reader_code_is_reported`<br>`test_an_unknown_reader_is_404`<br>`test_a_card_that_cannot_borrow_stops_there` |
| TC-01.3 | AC-07, 2a | Thẻ hết hạn hôm qua | `test_card_that_expired_yesterday_is_refused_with_the_date`<br>`test_bad_card_is_explained_and_nothing_can_be_lent`<br>`test_a_bad_card_is_still_an_answer` |
| TC-01.4 | 2a, giá trị biên | Hôm nay đúng là ngày cuối của hạn thẻ | `test_card_is_valid_on_its_last_day` |
| TC-01.5 | AC-08, 2b | Thẻ đang bị khóa | `test_locked_card_is_refused` |
| TC-01.6 | GĐ-2 | Bạn đọc đang giữ một tài liệu quá hạn | `test_an_overdue_loan_does_not_block_the_card` |
| TC-02.1 | AC-01 | Tìm mã học phần có đúng 3 nhan đề | `test_searching_by_course_finds_exactly_its_titles`<br>`test_a_stranger_finds_the_three_titles_of_a_course`<br>`test_the_scenario_of_wireframe_3` |
| TC-02.2 | Bước 1, 2 | Tìm lần lượt theo cả 6 tiêu chí | `test_titles_are_found_by_each_criterion_in_name_order` |
| TC-02.3 | Bước 1 | Gõ hoa, thường, có dấu, không dấu, thừa dấu cách | `test_the_way_people_type_does_not_matter` |
| TC-02.4 | 2a | Từ cần tìm không khớp nhan đề nào | `test_nothing_found_is_an_empty_answer`<br>`test_nothing_found_is_still_an_answer`<br>`test_nothing_found_says_what_to_try` |
| TC-02.5 | Bước 3, 4 | Mở một nhan đề có 2 bản, 1 bản dán dấu đỏ | `test_opening_a_title_shows_where_it_stands_and_every_copy`<br>`test_opening_a_title_explains_every_copy` |
| TC-02.6 | 4a | Nhan đề hết bản sẵn sàng | `test_a_title_without_a_free_copy_cannot_be_added`<br>`test_out_of_copies_is_not_the_same_as_reading_only` |
| TC-02.7 | 4b | Nhan đề là tạp chí | `test_a_magazine_is_read_in_the_library`<br>`test_a_magazine_is_for_reading_in_the_library` |
| TC-02.8 | AC-02 | Nhan đề còn 2 bản, CBTV ghi mượn 1 bản | `test_lending_a_copy_leaves_one_less_on_the_search_page` |
| TC-03.1 | AC-03 | Thẻ hợp lệ, thêm 2 bản sẵn sàng rồi gửi phiếu | `test_the_draft_is_filled_in_from_what_the_library_knows`<br>`test_the_draft_comes_filled_in`<br>`test_sending_a_request`<br>`test_a_sent_request_waits_in_the_queue_and_holds_nothing_yet` |
| TC-03.2 | 1a, 4c | Trong phiếu có một bản không còn sẵn sàng | `test_one_wrong_copy_stops_the_whole_request_and_is_named`<br>`test_a_copy_taken_meanwhile_is_named` |
| TC-03.3 | 3a | Phiếu chưa có tài liệu nào | `test_an_empty_draft_cannot_be_sent`<br>`test_an_empty_draft_still_shows_who_is_asking` |
| TC-03.4 | 4a | Thẻ hết hạn hoặc bị khóa | `test_a_bad_card_cannot_send_a_request`<br>`test_an_expired_card_is_told_before_anything_is_saved` |
| TC-03.5 | AC-04, 4b | Đang mượn 2, đang chờ 1 sách tham khảo, gửi thêm 1 | `test_waiting_documents_count_against_the_limit`<br>`test_a_request_over_the_limit_is_refused_and_not_saved`<br>`test_the_document_over_the_limit_is_pointed_out` |
| TC-03.6 | 4b, giá trị biên | Sinh viên gửi phiếu 5 tài liệu, rồi 6 tài liệu | `test_a_student_asks_for_at_most_five_documents_at_a_time` |
| TC-03.7 | 4b | Nhóm đối tượng khác, mức 3 cuốn tính chung mọi loại | `test_the_group_total_counts_waiting_documents_too` |
| TC-03.8 | Bước 3 | Bấm Gửi phiếu hai lần liền | `test_sending_the_same_request_again_is_refused`<br>`test_pressing_send_twice_makes_one_request` |
| TC-03.9 | AC-05, NFR-03 | Mở trang Phiếu yêu cầu của tôi | `test_readers_see_only_their_own_requests`<br>`test_readers_see_only_their_own_requests_newest_first`<br>`test_the_scenario_of_wireframe_4_for_the_reader` |
| TC-04.1 | Bước 1 | Có nhiều phiếu đang chờ | `test_the_queue_serves_the_earliest_request_first`<br>`test_the_queue_shows_the_earliest_request_first` |
| TC-04.2 | Bước 2 | Mở một phiếu | `test_an_opened_request_says_where_each_copy_stands` |
| TC-04.3 | AC-06 | Phiếu 2 tài liệu: ghi 1 “đã lấy”, 1 “không tìm thấy” | `test_recording_the_results_makes_the_request_ready`<br>`test_the_last_result_decides_where_the_request_goes`<br>`test_the_scenario_of_wireframe_4_for_the_staff` |
| TC-04.4 | 3a | Bản vừa có người mượn trước khi CBTV lấy | `test_a_copy_taken_meanwhile_is_recorded_as_not_found`<br>`test_a_copy_lent_meanwhile_cannot_be_picked`<br>`test_one_copy_is_held_for_only_one_request` |
| TC-04.5 | 4a | Không lấy được bản nào | `test_a_request_with_nothing_found_closes_itself`<br>`test_a_request_with_nothing_picked_closes_itself` |
| TC-04.6 | 5a | Bạn đọc không đến nhận, CBTV hủy phiếu | `test_cancelling_frees_the_copies_nobody_came_for`<br>`test_cancelling_a_request_nobody_came_for`<br>`test_cancelling_asks_once` |
| TC-04.7 | SM-2 | Ghi lại kết quả đã ghi; hủy phiếu chưa sẵn sàng nhận | `test_a_recorded_result_cannot_be_turned_around`<br>`test_only_a_ready_request_can_be_cancelled`<br>`test_a_result_is_written_only_once` |
| TC-04.8 | NFR-02 | Hai CBTV ghi hai kết quả cuối cùng một lúc | `test_the_last_two_results_recorded_together_make_the_request_ready`<br>`test_another_desk_already_recorded_it` |
| TC-05.1 | AC-02 | Ghi mượn một bản sẵn sàng | `test_lending_records_the_loan_and_moves_the_copy`<br>`test_lending_answers_exactly_as_designed` |
| TC-05.2 | AC-09, AC-10, 3a | Sinh viên giữ 2 rồi 3 sách tham khảo, mượn thêm 1 | `test_type_limit_counts_documents_already_accepted_in_this_loan`<br>`test_limits_at_their_boundaries`<br>`test_when_nothing_can_be_lent_nothing_changes`<br>`test_the_scenario_of_wireframe_1` |
| TC-05.3 | BR-03, giá trị biên | Đủ 12 ô của bảng hạn mức, mỗi ô thử tại mức và vượt 1 | `test_each_cell_at_its_boundary`<br>`test_the_website_starts_with_the_numbers_of_the_process` |
| TC-05.4 | AC-11, 3a | Sinh viên mượn 6 giáo trình trong một lần | `test_a_student_takes_at_most_five_documents_at_a_time` |
| TC-05.5 | AC-12, 3a | Đối tượng khác giữ 2 giáo trình, 1 sách tham khảo, mượn thêm 1 | `test_the_group_total_covers_every_type` |
| TC-05.6 | AC-13, 3b | Bản dán dấu đỏ; báo, tạp chí; thử với cả 4 nhóm | `test_copies_that_cannot_leave_are_refused_for_every_group`<br>`test_red_label_copy_is_refused`<br>`test_magazine_is_refused` |
| TC-05.7 | 3c | Số ĐKCB không có, nhập trùng, bản đang mượn, bản giữ cho người khác | `test_unknown_number_and_repeated_number_are_refused`<br>`test_copy_on_loan_is_refused`<br>`test_a_held_copy_goes_only_to_the_reader_who_asked_for_it`<br>`test_preview_keeps_the_order_and_explains_each_refusal` |
| TC-05.8 | AC-14 | Ngày 06/10/2026 sinh viên mượn giáo trình, chuyên ngành, tham khảo | `test_due_dates_follow_the_policy_of_the_reader_group`<br>`test_due_date_is_the_day_of_borrowing_plus_the_days_of_the_policy`<br>`test_due_date_adds_nothing_else` |
| TC-05.9 | 4a | Giảng viên mượn giáo trình, quy trình không nêu số ngày | `test_policy_without_days_asks_the_librarian_for_a_date`<br>`test_the_librarian_sets_the_due_date_when_the_policy_has_none`<br>`test_nothing_is_lent_while_a_due_date_is_missing`<br>`test_a_lecturer_needs_a_due_date_from_the_librarian`<br>`test_the_rule_gives_no_number_of_days`<br>`test_a_date_typed_by_the_staff_is_kept` |
| TC-05.10 | Bước 6 | Ghi mượn theo phiếu, bạn đọc chỉ nhận 1 trong 2 bản đã lấy | `test_lending_by_request_closes_it_and_releases_the_rest`<br>`test_lending_what_the_request_holds`<br>`test_the_reader_takes_only_one_of_two_copies` |
| TC-05.11 | 1a | Gọi thẳng API để ghi mượn cho thẻ không hợp lệ | `test_a_bad_card_cannot_borrow_even_by_calling_the_api` |
| TC-05.12 | AC-17, 6a, NFR-02 | Hai quầy cùng ghi một bản; hai quầy cùng ghi cho một người còn 1 suất | `test_the_same_copy_goes_to_only_one_of_two_readers`<br>`test_two_desks_cannot_push_one_reader_over_the_limit`<br>`test_another_desk_takes_the_copy_first` |
| TC-05.13 | Bước 5 | Bấm Ghi mượn hai lần liền | `test_sending_the_same_loan_twice_makes_one_loan`<br>`test_pressing_lend_twice_makes_one_loan` |
| TC-06.1 | AC-15, 2a | Nhận trả 1 trong 3 cuốn đang giữ, có cuốn quá hạn | `test_taking_back_closes_the_loan_and_frees_the_copy`<br>`test_taking_back_a_document`<br>`test_the_scenario_of_wireframe_2` |
| TC-06.2 | 1a | Nhập số ĐKCB của bản không ai mượn | `test_a_copy_nobody_borrowed_has_no_open_loan`<br>`test_nothing_to_take_back_is_404` |
| TC-06.3 | 3a | Tài liệu hư hỏng, CBTV chưa xác nhận | `test_a_damaged_document_stays_on_loan_until_the_staff_confirms` |
| TC-06.4 | NFR-02 | Hai quầy cùng nhận trả một bản | `test_a_loan_is_taken_back_only_once` |
| TC-07.1 | Bước 3 | Đăng nhập đúng | `test_logging_in_tells_who_and_which_roles`<br>`test_the_front_door_leads_to_the_right_page`<br>`test_wrong_password_then_right_one` |
| TC-07.2 | 2a | Sai tên đăng nhập; đúng tên nhưng sai mật khẩu | `test_wrong_name_and_wrong_password_get_the_same_answer` |
| TC-07.3 | AC-16, 3a | Bạn đọc mở thẳng địa chỉ trang của CBTV | `test_each_account_opens_only_its_own_pages`<br>`test_each_account_reaches_only_what_its_roles_allow` |
| TC-07.4 | FR-13 | Chưa đăng nhập; cookie bị sửa; đã đăng xuất | `test_a_stranger_gets_only_what_is_open_to_anyone`<br>`test_a_forged_cookie_means_not_logged_in`<br>`test_logging_out_ends_the_session`<br>`test_logging_out_closes_the_desk` |
| TC-07.5 | NFR-03 | Xem mật khẩu lưu trong CSDL | `test_hash_hides_the_password_and_differs_each_time` |
| TC-HT.1 | B1 đến B7 | Một cuốn sách đi trọn quy trình trên trình duyệt | `test_one_book_through_the_whole_process` |
| TC-HT.2 | NFR-01 | 120 lượt tra cứu trên kho hơn 10.000 bản | `test_searching_ten_thousand_copies` |
| TC-HT.3 | NFR-05 | Lỗi kỹ thuật và lỗi nghiệp vụ | `test_technical_trouble_is_told_in_vietnamese_without_internals`<br>`test_a_refusal_says_what_to_do_next` |
| TC-HT.4 | NFR-07 | Rà mọi chức năng | `test_loans_and_requests_are_never_deleted` |
| TC-HT.5 | Triển khai | Khởi động bằng một lệnh trên máy mới | `test_one_command_starts_the_website` |

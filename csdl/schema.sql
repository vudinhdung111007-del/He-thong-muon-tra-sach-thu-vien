-- CSDL khâu mượn kèm ghi trả, 12 bảng. Cần MySQL 8.0.16 trở lên, vì bản cũ hơn bỏ qua CHECK.
-- File này sinh từ csdl.py, muốn đổi thì sửa csdl.py rồi chạy lại. Bảng được tham chiếu đứng trước.

-- Nhóm bạn đọc
CREATE TABLE reader_group (
    group_code   VARCHAR(10) PRIMARY KEY,  -- SV, CBGV, NCV, KHAC
    name         VARCHAR(60) NOT NULL UNIQUE,  -- Tên nhóm
    max_per_loan SMALLINT,  -- Số tài liệu tối đa mỗi lần mượn; NULL là quy định không nêu
    max_total    SMALLINT,  -- Tổng số cuốn tối đa đang giữ, tính chung mọi loại; NULL là không tính chung
    CONSTRAINT ck_reader_group_max_per_loan CHECK (max_per_loan >= 1),
    CONSTRAINT ck_reader_group_max_total CHECK (max_total >= 1)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Loại tài liệu
CREATE TABLE document_type (
    type_code  VARCHAR(10) PRIMARY KEY,  -- GT, CN, TK, BTC
    name       VARCHAR(80) NOT NULL UNIQUE,  -- Tên loại
    can_borrow BOOLEAN     NOT NULL DEFAULT TRUE  -- Có được mượn về nhà không (BR-04)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Hạn mức
CREATE TABLE lending_policy (
    group_code VARCHAR(10) NOT NULL,  -- Nhóm bạn đọc
    type_code  VARCHAR(10) NOT NULL,  -- Loại tài liệu
    max_copies SMALLINT    NOT NULL,  -- Số cuốn tối đa đang giữ của loại này (BR-03)
    loan_days  SMALLINT,  -- Số ngày mượn (BR-05); NULL là quy định không nêu
    PRIMARY KEY (group_code, type_code),
    CONSTRAINT fk_lending_policy_group_code FOREIGN KEY (group_code) REFERENCES reader_group (group_code),
    CONSTRAINT fk_lending_policy_type_code FOREIGN KEY (type_code) REFERENCES document_type (type_code),
    CONSTRAINT ck_lending_policy_max_copies CHECK (max_copies >= 1),
    CONSTRAINT ck_lending_policy_loan_days CHECK (loan_days >= 1)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Người dùng
CREATE TABLE user_account (
    user_code     VARCHAR(20)  PRIMARY KEY,  -- Mã ghi trên thẻ, dùng làm tên đăng nhập
    full_name     VARCHAR(120) NOT NULL,  -- Họ tên
    password_hash VARCHAR(255) NOT NULL  -- Mật khẩu dạng băm (NFR-03)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Bạn đọc
CREATE TABLE reader (
    user_code       VARCHAR(20)  PRIMARY KEY,  -- Người dùng là bạn đọc
    group_code      VARCHAR(10)  NOT NULL,  -- Nhóm bạn đọc
    unit            VARCHAR(120) NOT NULL,  -- Lớp, khoa hoặc đơn vị
    card_expires_on DATE         NOT NULL,  -- Ngày cuối cùng thẻ còn hiệu lực
    card_status     VARCHAR(10)  NOT NULL DEFAULT 'active',  -- Thẻ đang dùng hay bị khóa
    CONSTRAINT fk_reader_user_code FOREIGN KEY (user_code) REFERENCES user_account (user_code),
    CONSTRAINT fk_reader_group_code FOREIGN KEY (group_code) REFERENCES reader_group (group_code),
    CONSTRAINT ck_reader_card_status CHECK (card_status IN ('active', 'locked'))
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Cán bộ thư viện
CREATE TABLE staff (
    user_code VARCHAR(20) PRIMARY KEY,  -- Người dùng là cán bộ thư viện
    CONSTRAINT fk_staff_user_code FOREIGN KEY (user_code) REFERENCES user_account (user_code)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Nhan đề
CREATE TABLE title (
    title_id      INT          PRIMARY KEY AUTO_INCREMENT,  -- Số tự tăng
    name          VARCHAR(255) NOT NULL,  -- Nhan đề
    type_code     VARCHAR(10)  NOT NULL,  -- Loại tài liệu
    publisher     VARCHAR(160),  -- Nhà xuất bản
    publish_place VARCHAR(80),  -- Nơi xuất bản
    publish_year  SMALLINT,  -- Năm xuất bản
    isbn          VARCHAR(20)  UNIQUE,  -- ISBN hoặc ISSN, nếu có
    ddc           VARCHAR(20)  NOT NULL,  -- Chỉ số phân loại DDC
    cutter        VARCHAR(20)  NOT NULL,  -- Chỉ số Cutter
    CONSTRAINT fk_title_type_code FOREIGN KEY (type_code) REFERENCES document_type (type_code)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Từ tra cứu
CREATE TABLE search_term (
    title_id INT          NOT NULL,  -- Nhan đề
    kind     VARCHAR(10)  NOT NULL,  -- Tác giả, từ khóa hay mã học phần
    value    VARCHAR(160) NOT NULL,  -- Mỗi dòng đúng một tác giả, một từ khóa hoặc một mã học phần
    PRIMARY KEY (title_id, kind, value),
    CONSTRAINT fk_search_term_title_id FOREIGN KEY (title_id) REFERENCES title (title_id),
    CONSTRAINT ck_search_term_kind CHECK (kind IN ('author', 'keyword', 'course')),
    INDEX ix_term (kind, value)  -- tra cứu theo tác giả, từ khóa, mã học phần
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Bản tài liệu
CREATE TABLE copy (
    accession_no VARCHAR(20) PRIMARY KEY,  -- Số đăng ký cá biệt dán trên từng cuốn
    title_id     INT         NOT NULL,  -- Nhan đề của cuốn này
    red_label    BOOLEAN     NOT NULL DEFAULT FALSE,  -- Có dán dấu đỏ không (BR-04)
    status       VARCHAR(10) NOT NULL DEFAULT 'available',  -- Sẵn sàng, giữ chỗ, đang mượn (SM-1)
    CONSTRAINT fk_copy_title_id FOREIGN KEY (title_id) REFERENCES title (title_id),
    CONSTRAINT ck_copy_status CHECK (status IN ('available', 'held', 'on_loan'))
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Lượt mượn
CREATE TABLE loan (
    loan_id      INT         PRIMARY KEY AUTO_INCREMENT,  -- Số tự tăng
    reader_code  VARCHAR(20) NOT NULL,  -- Bạn đọc mượn
    accession_no VARCHAR(20) NOT NULL,  -- Bản được mượn
    borrowed_on  DATE        NOT NULL,  -- Ngày mượn
    due_on       DATE,  -- Hạn trả lúc cho mượn; NULL là không giới hạn
    returned_on  DATE,  -- Ngày trả; NULL là đang mượn
    lent_by      VARCHAR(20) NOT NULL,  -- Cán bộ ghi mượn
    received_by  VARCHAR(20),  -- Cán bộ nhận trả; có khi và chỉ khi có ngày trả
    CONSTRAINT fk_loan_reader_code FOREIGN KEY (reader_code) REFERENCES reader (user_code),
    CONSTRAINT fk_loan_accession_no FOREIGN KEY (accession_no) REFERENCES copy (accession_no),
    CONSTRAINT fk_loan_lent_by FOREIGN KEY (lent_by) REFERENCES staff (user_code),
    CONSTRAINT fk_loan_received_by FOREIGN KEY (received_by) REFERENCES staff (user_code),
    CONSTRAINT ck_loan_due_on CHECK (due_on >= borrowed_on),
    CONSTRAINT ck_loan_returned_on CHECK (returned_on >= borrowed_on),
    CONSTRAINT ck_loan_closed CHECK ((returned_on IS NULL) = (received_by IS NULL)),  -- ngày trả và CBTV nhận trả cùng trống hoặc cùng có
    UNIQUE INDEX uq_loan_open ((CASE WHEN returned_on IS NULL THEN accession_no END))  -- mỗi bản chỉ có một lượt mượn đang mở (NFR-02)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Phiếu yêu cầu
CREATE TABLE borrow_request (
    request_id   INT         PRIMARY KEY AUTO_INCREMENT,  -- Số tự tăng, báo cho bạn đọc
    reader_code  VARCHAR(20) NOT NULL,  -- Bạn đọc gửi phiếu
    requested_at DATETIME    NOT NULL,  -- Lúc gửi phiếu, để xếp thứ tự chờ
    status       VARCHAR(12) NOT NULL DEFAULT 'processing',  -- Đang xử lý, sẵn sàng nhận, đã đóng, đã hủy (SM-2)
    CONSTRAINT fk_borrow_request_reader_code FOREIGN KEY (reader_code) REFERENCES reader (user_code),
    CONSTRAINT ck_borrow_request_status CHECK (status IN ('processing', 'ready', 'closed', 'cancelled')),
    INDEX ix_queue (status, requested_at)  -- danh sách phiếu chờ, phiếu gửi trước đứng trước
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

-- Mục yêu cầu
CREATE TABLE request_item (
    request_id   INT         NOT NULL,  -- Phiếu
    accession_no VARCHAR(20) NOT NULL,  -- Bản được yêu cầu
    result       VARCHAR(12) NOT NULL DEFAULT 'searching',  -- Đang tìm, đã lấy, không tìm thấy
    PRIMARY KEY (request_id, accession_no),
    CONSTRAINT fk_request_item_request_id FOREIGN KEY (request_id) REFERENCES borrow_request (request_id),
    CONSTRAINT fk_request_item_accession_no FOREIGN KEY (accession_no) REFERENCES copy (accession_no),
    CONSTRAINT ck_request_item_result CHECK (result IN ('searching', 'picked', 'not_found'))
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4;

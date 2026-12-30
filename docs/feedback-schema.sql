-- FEEDBACK-001. Dedicated database only. Do not use an existing client's database.
CREATE TABLE IF NOT EXISTS okb_reactions (
  article VARCHAR(100) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  visitor CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (article, visitor)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS okb_comments (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  article VARCHAR(100) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  display_name VARCHAR(80) NOT NULL,
  email VARCHAR(254) NOT NULL,
  body TEXT NOT NULL,
  status ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending',
  consent_version VARCHAR(64) NOT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  moderated_at TIMESTAMP NULL DEFAULT NULL,
  author_reply TEXT NULL,
  PRIMARY KEY (id), KEY public_list (article,status,id), KEY moderation (status,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS okb_feedback_limits (
  bucket CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  window_start BIGINT UNSIGNED NOT NULL,
  hits INT UNSIGNED NOT NULL DEFAULT 1,
  PRIMARY KEY (bucket,window_start), KEY cleanup (window_start)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

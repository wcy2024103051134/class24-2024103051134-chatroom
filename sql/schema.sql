-- =====================================================================
-- 项目一：用 Redis 开发一个聊天室网站
-- 建库建表脚本（MySQL 8.0 / InnoDB / utf8mb4），可直接执行：
--   mysql -u root -p < sql/schema.sql
-- 说明：MySQL 是权威持久层，唯一性的最终裁决权在 account 主键与
--       message.idem_key 唯一索引上。
-- =====================================================================

DROP DATABASE IF EXISTS chatroom;
CREATE DATABASE chatroom DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE chatroom;

-- 1) 账号表：昵称唯一约束是唯一性的最终裁决
CREATE TABLE account (
  nick          VARCHAR(32)  NOT NULL COMMENT '昵称，1~32 位，全局唯一',
  created_at    DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
  last_login_at DATETIME(3)  NULL COMMENT '最近登录时间',
  status        TINYINT      NOT NULL DEFAULT 1 COMMENT '1 正常 / 0 禁用',
  PRIMARY KEY (nick),
  CONSTRAINT ck_account_nick_len CHECK (CHAR_LENGTH(nick) BETWEEN 1 AND 32)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='账号表（权威）';

-- 2) 消息表：幂等键唯一约束保证重复归档被丢弃
CREATE TABLE message (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '自增主键，兼作翻页游标',
  idem_key   CHAR(32)        NOT NULL COMMENT '幂等键（UUID4 hex），与 Redis 消息体同值',
  nick       VARCHAR(32)     NOT NULL COMMENT '冗余昵称，读历史不必关联账号表',
  seq        BIGINT UNSIGNED NOT NULL COMMENT '昵称内自增序号',
  content    VARCHAR(500)    NOT NULL COMMENT '正文，不超过 500 字',
  send_time  DATETIME(3)     NOT NULL COMMENT '发送时间（毫秒）',
  PRIMARY KEY (id),
  UNIQUE KEY uk_message_idem (idem_key),
  KEY idx_message_send_time (send_time),
  KEY idx_message_nick_seq (nick, seq)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='消息表（权威）';

-- 3) 审计表：登录/登出留痕
CREATE TABLE audit_log (
  id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  nick       VARCHAR(32)  NOT NULL COMMENT '昵称',
  action     ENUM('login','logout') NOT NULL COMMENT '动作',
  ip         VARCHAR(45)  NOT NULL COMMENT '来源 IP',
  created_at DATETIME(3)  NOT NULL COMMENT '发生时间',
  PRIMARY KEY (id),
  KEY idx_audit_nick_time (nick, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='审计表';

-- 验收自检：三张表与索引是否存在
SHOW TABLES;
SHOW INDEX FROM message;
# Alert Dashboard

這是**Python**基於 **Streamlit** 開發的告警監控儀表板，用於視覺化與過濾系統告警資訊。

## 🚀 主要功能

- **即時總覽**：顯示告警總數、不同嚴重等級（Severity）的分佈。
- **多維度篩選**：
  - **時間範圍**：支援快速選取（如近 1 小時、24 小時）或自訂區間。
  - **環境篩選**：過濾 Production、Staging 等環境。
  - **嚴重度篩選**：專注於 Critical 或 Warning 等級告警。
  - **服務排除 (Exclude Service)**：可排除特定 Service 的告警雜訊。
- **互動式圖表**：提供直觀的數據趨勢圖。

## 🛠️ 快速部署 (Docker Compose)

本專案已整合 Docker 環境，可透過 Docker Compose 快速啟動應用程式。

### 前置需求
- 已佈署Alerta(https://github.com/alerta/alerta)
- Alerta DB新建dashboard schema並建立trigger
- Docker Desktop 或 Docker Engine
- Docker Compose

### Alerta postgres

1. **創建schema + 事件表**
```sql
BEGIN;

-- 1.1 建立獨立 schema
CREATE SCHEMA IF NOT EXISTS dashboard;

-- 1.2 事件表：append-only
-- 使用 IDENTITY 避免依賴 uuid extension
CREATE TABLE IF NOT EXISTS dashboard.alert_events (
  event_id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

  -- 對應 alerts row
  alert_id          text NOT NULL,

  event_time        timestamp without time zone NOT NULL,
  environment       text,
  resource          text,
  event             text,
  customer          text,
  severity          text,
  status            text,
  "group"          text,
  service           text[],
  origin            text,
  type              text,

  -- 常用展示欄位
  value             text,
  text              text,
  tags              text[],
  attributes        jsonb,

  -- 時間欄位（冗餘）
  create_time       timestamp without time zone,
  receive_time      timestamp without time zone,
  last_receive_id   text,
  last_receive_time timestamp without time zone,
  update_time       timestamp without time zone,

  duplicate_count   integer,

  -- 寫入稽核
  inserted_at       timestamp without time zone NOT NULL DEFAULT now(),
  op                text NOT NULL
);

-- 1.3 去重：避免同一次接收被重複記錄
CREATE UNIQUE INDEX IF NOT EXISTS ux_alert_events_dedupe
  ON dashboard.alert_events (alert_id, event_time, COALESCE(last_receive_id, ''));

-- 1.4 查詢加速索引
CREATE INDEX IF NOT EXISTS ix_alert_events_event_time
  ON dashboard.alert_events (event_time);

CREATE INDEX IF NOT EXISTS ix_alert_events_env_time
  ON dashboard.alert_events (environment, event_time);

CREATE INDEX IF NOT EXISTS ix_alert_events_resource_time
  ON dashboard.alert_events (resource, event_time);

CREATE INDEX IF NOT EXISTS ix_alert_events_severity_time
  ON dashboard.alert_events (severity, event_time);

CREATE INDEX IF NOT EXISTS ix_alert_events_status_time
  ON dashboard.alert_events (status, event_time);

COMMIT;
```

2. **創建trigger function + trigger（監聽 public.alerts）**
```sql
BEGIN;

-- 2.1 建立/更新觸發器函式
CREATE OR REPLACE FUNCTION dashboard.capture_alert_event()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  v_event_time timestamp without time zone;
BEGIN
  -- 僅在 INSERT 或 last_receive_time / last_receive_id 發生變化時才寫入事件表
  IF TG_OP = 'INSERT'
     OR NEW.last_receive_time IS DISTINCT FROM OLD.last_receive_time
     OR NEW.last_receive_id   IS DISTINCT FROM OLD.last_receive_id
  THEN
    v_event_time := COALESCE(NEW.last_receive_time, NEW.update_time, now());

    INSERT INTO dashboard.alert_events (
      alert_id,
      event_time,
      environment,
      resource,
      event,
      customer,
      severity,
      status,
      "group",
      service,
      origin,
      type,
      value,
      text,
      tags,
      attributes,
      create_time,
      receive_time,
      last_receive_id,
      last_receive_time,
      update_time,
      duplicate_count,
      op
    ) VALUES (
      NEW.id,
      v_event_time,
      NEW.environment,
      NEW.resource,
      NEW.event,
      NEW.customer,
      NEW.severity,
      NEW.status,
      NEW."group",
      NEW.service,
      NEW.origin,
      NEW.type,
      NEW.value,
      NEW.text,
      NEW.tags,
      NEW.attributes,
      NEW.create_time,
      NEW.receive_time,
      NEW.last_receive_id,
      NEW.last_receive_time,
      NEW.update_time,
      NEW.duplicate_count,
      TG_OP
    ) ON CONFLICT DO NOTHING;
  END IF;

  RETURN NEW;
END;
$$;

-- 2.2 建立 trigger（避免重複建立先 DROP 再 CREATE）
DROP TRIGGER IF EXISTS trg_capture_alert_event ON public.alerts;

CREATE TRIGGER trg_capture_alert_event
AFTER INSERT OR UPDATE ON public.alerts
FOR EACH ROW
EXECUTE FUNCTION dashboard.capture_alert_event();

COMMIT;
```

3. **創建dashboard使用者並給予alerts表讀取權限**
```sql
-- 1. 創建使用者 user (請將 'password' 替換為實際密碼)
CREATE USER your_user WITH PASSWORD 'password';

-- 2. 授予dashboard的權限
GRANT CONNECT ON DATABASE dashboard TO your_user;

GRANT USAGE ON SCHEMA dashboard TO your_user;

-- 4. 授予 public schema 中 "現有" 所有資料表的 SELECT (讀取) 權限
GRANT SELECT ON ALL TABLES IN SCHEMA dashboard TO your_user;

-- 5. 授予your_user alerts表权限
GRANT USAGE ON SCHEMA public TO your_user;
GRANT SELECT ON TABLE public.alerts TO your_user;

```


### 啟動步驟

1. **複製專案**
   ```bash
   git clone <repo-url>
   cd Alert_Dashboard
   ```

2. **啟動服務**
   執行以下指令以建置並在背景啟動服務：
   ```bash
   docker-compose up -d --build
   ```
   > 此指令會啟動 `app` (Streamlit 儀表板) 默認8501端口。

3. **訪問儀表板**
   打開瀏覽器訪問：
   [http://localhost:8501](http://localhost:8501)

### 停止服務
若要停止並移除容器：
```bash
docker-compose down
```
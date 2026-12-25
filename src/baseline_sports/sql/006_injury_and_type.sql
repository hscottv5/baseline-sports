-- body_area is now called injury, and severity is now called type: what is hurt, and what kind of
-- injury or treatment it is. Every file here runs every time, so rename only if it is still needed.
DO $$
BEGIN
    IF EXISTS (SELECT FROM information_schema.columns
               WHERE table_schema = current_schema AND table_name = 'injury_report'
                 AND column_name = 'body_area') THEN
        ALTER TABLE injury_report RENAME COLUMN body_area TO injury;
        ALTER TABLE injury_report RENAME COLUMN severity TO type;
    END IF;
END $$;

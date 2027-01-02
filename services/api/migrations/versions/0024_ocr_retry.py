"""Restrict OCR retries to due jobs and bind terminal writes to the selected document."""

from alembic import op

revision = "0024"
down_revision = "0023"


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        ALTER POLICY visible ON documents USING (
            user_id=NULLIF(current_setting('grove.user_id',true),'')
            OR (current_setting('grove.task',true)='ocr' AND (
                state='pending'
                OR (state='failed' AND attempts<3
                    AND next_retry_at<=extract(epoch FROM statement_timestamp()))
                OR (state IN ('review_required','failed','dead_letter')
                    AND id=ANY(string_to_array(current_setting('grove.document_batch',true),',')))
            ))
            OR (current_setting('grove.task',true)='purge' AND (
                state='delete_pending'
                OR (state='deleted'
                    AND id=ANY(string_to_array(current_setting('grove.document_batch',true),',')))
            ))
        )
    """)
    op.execute("""
        ALTER POLICY change_row ON documents USING (
            user_id=NULLIF(current_setting('grove.user_id',true),'')
            OR (current_setting('grove.task',true)='ocr' AND (
                state='pending'
                OR (state='failed' AND attempts<3
                    AND next_retry_at<=extract(epoch FROM statement_timestamp()))
            ))
            OR (current_setting('grove.task',true)='purge' AND state='delete_pending')
        ) WITH CHECK (
            user_id=NULLIF(current_setting('grove.user_id',true),'')
            OR (current_setting('grove.task',true)='ocr'
                AND state IN ('review_required','failed','dead_letter')
                AND id=ANY(string_to_array(current_setting('grove.document_batch',true),',')))
            OR (current_setting('grove.task',true)='purge' AND state='deleted')
        )
    """)


def downgrade():
    raise RuntimeError("Forward only. Restore the verified backup in an isolated database.")

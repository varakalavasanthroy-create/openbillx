"""Restrict identity lookups and job routing to transaction-local scopes."""

from alembic import op

revision = "0017"
down_revision = "0016"


def upgrade():
    op.create_index("ix_sessions_owner_created", "sessions", ["user_id", "created_at", "id"])
    op.create_index("ix_documents_owner_created", "documents", ["user_id", "created_at", "id"])
    op.create_index("ix_documents_queue", "documents", ["state", "created_at", "id"])
    op.create_index("ix_memberships_owner_created", "memberships", ["user_id", "created_at", "id"])
    op.create_index(
        "ix_stock_store_created", "stock_movements", ["tenant_id", "store_id", "created_at", "id"]
    )
    if op.get_bind().dialect.name != "postgresql":
        return

    # Settings are bound by the server. None is populated directly from a tenant header.
    uid = "NULLIF(current_setting('grove.user_id',true),'')"
    tid = "NULLIF(current_setting('grove.tenant_id',true),'')"
    token = "NULLIF(current_setting('grove.session_hash',true),'')"
    invite = "NULLIF(current_setting('grove.invitation_hash',true),'')"
    email = "NULLIF(current_setting('grove.lookup_email',true),'')"
    work = "current_setting('grove.task',true)"
    owner = f"user_id={uid}"
    business = f"tenant_id={tid}"
    selected = f"id={tid}"

    def policies(table, read, insert, modify, check, remove=None):
        # Identifiers and expressions are fixed migration constants.
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY visible ON {table} FOR SELECT USING ({read})")
        op.execute(f"CREATE POLICY new_row ON {table} FOR INSERT WITH CHECK ({insert})")
        if modify:
            op.execute(
                f"CREATE POLICY change_row ON {table} FOR UPDATE USING ({modify}) WITH CHECK ({check})"
            )
        if remove:
            op.execute(f"CREATE POLICY remove_row ON {table} FOR DELETE USING ({remove})")

    # Token lookup grants read access to one live session only. Session writes need an owner.
    active = f"token_hash={token} AND expires_at > extract(epoch FROM statement_timestamp())"
    policies("sessions", f"{owner} OR ({active})", owner, None, None, owner)
    policies("memberships", f"{owner} OR {business}", business, business, business, business)
    account = f"id={uid}"
    lookup = f"""{account} OR email={email} OR EXISTS (
        SELECT 1 FROM sessions s WHERE s.user_id=users.id AND s.{active})"""
    staff = f"EXISTS (SELECT 1 FROM memberships m WHERE m.user_id=users.id AND m.tenant_id={tid})"
    # SELECT FOR UPDATE needs the update policy before password/session verification.
    policies("users", f"({lookup}) OR {staff}", account, lookup, account)
    pending = f"token_hash={invite} AND NOT accepted AND expires_at > extract(epoch FROM statement_timestamp())"
    policies(
        "invitations",
        f"{business} OR ({pending})",
        business,
        f"{business} OR ({pending})",
        business,
    )

    # Worker routing uses opaque IDs. Payload access still requires the selected tenant.
    ticks = f"{business} OR {work}='dispatch'"
    policies("work_ticks", ticks, business, business, business, business)
    member = (
        f"EXISTS (SELECT 1 FROM memberships m WHERE m.tenant_id=tenants.id AND m.user_id={uid})"
    )
    reward = (
        f"EXISTS (SELECT 1 FROM reward_links r WHERE r.tenant_id=tenants.id AND r.user_id={uid})"
    )
    route = (
        f"({work}='dispatch' AND EXISTS (SELECT 1 FROM work_ticks w WHERE w.tenant_id=tenants.id))"
    )
    lock = f"{selected} OR {member} OR {route}"
    policies("tenants", f"{lock} OR {reward}", selected, lock, selected)

    # Clocks contain no wallet payload. A user can only remove the single detached
    # clock that the server previously selected via that user's own alert.
    clock = f"EXISTS (SELECT 1 FROM wallet_alerts a WHERE a.clock_id=delivery_clock.id AND a.user_id={uid})"
    detached = "id=NULLIF(current_setting('grove.detached_clock',true),'')"
    timer = f"{work}='reminders'"
    policies(
        "delivery_clock",
        f"{timer} OR {clock} OR {detached}",
        f"{uid} IS NOT NULL",
        f"{clock} OR ({timer} AND delivered_at IS NULL)",
        f"{timer} AND delivered_at IS NOT NULL",
        detached,
    )

    read = f"{owner} OR ({work}='ocr' AND state='pending') OR ({work}='purge' AND state='delete_pending')"
    written = f"""{owner} OR ({work}='ocr' AND state IN ('review_required','failed'))
        OR ({work}='purge' AND state='deleted')"""
    # PostgreSQL rechecks SELECT visibility on updated rows when a WHERE clause
    # reads columns. Permit the terminal state only for this locked batch.
    finished = f"""({written}) AND
        id=ANY(string_to_array(current_setting('grove.document_batch',true),','))"""
    policies("documents", f"({read}) OR ({finished})", owner, read, written)

    # The login lookup and binding share a round trip. Keep the row lock and
    # the separate post-lock session check in the API. No elevated privileges.
    op.execute("""
        CREATE FUNCTION public.grove_session_account(lookup_hash text, writing boolean, at_time bigint)
        RETURNS SETOF public.users LANGUAGE plpgsql VOLATILE SECURITY INVOKER
        AS $$
        BEGIN
          PERFORM set_config('grove.session_hash',lookup_hash,true);
          IF writing THEN
            RETURN QUERY SELECT u.* FROM public.users u JOIN public.sessions s ON u.id=s.user_id
             WHERE s.token_hash=lookup_hash AND s.expires_at>at_time FOR UPDATE OF u;
          ELSE
            RETURN QUERY SELECT u.* FROM public.users u JOIN public.sessions s ON u.id=s.user_id
             WHERE s.token_hash=lookup_hash AND s.expires_at>at_time;
          END IF;
        END $$""")


def downgrade():
    raise RuntimeError("Restore the pre-upgrade backup with the matching application release.")

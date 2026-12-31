"""Preserve evidence boundaries when a market claim maps to a narrower product test."""

# These are project decisions about the reported capabilities, not market facts.
FOLLOW_UP = {
    "001": (
        "S11-008",
        "A file replay is not vendor certification. Obtain versioned schemas and signed partner fixtures.",
    ),
    "002": (
        "S05-005",
        "Replay on signed clients and physical registers after interrupted checkout.",
    ),
    "003": (
        "S05-008",
        "QR retrieval is local. Verify template approval, provider delivery and receipt-only consent.",
    ),
    "004": ("S04-007", "Review lawful basis and verify erasure and withdrawal at every processor."),
    "005": (
        "S09-005",
        "Verify signed deep links, expired shares and cold-start handling on both operating systems.",
    ),
    "006": (
        "S10-004",
        "Validate multilingual recognition and handwriting on licensed, representative samples.",
    ),
    "007": (
        "S05-009",
        "A reviewed buyer request still needs IRP authorization and deadline validation.",
    ),
    "008": (
        "S10-011",
        "Verify the same amounts and readable glyphs on physical printers and native displays.",
    ),
    "009": (
        "S12-006",
        "Verify prescription restrictions, food service rules and lawful retention per vertical.",
    ),
    "010": (
        "S11-004",
        "A split schedule has no collection authority. Verify settlement and refunds with a payment partner.",
    ),
    "011": (
        "S10-008",
        "Exercise real microphone permissions, offline recognition and regional language models.",
    ),
    "012": (
        "S10-009",
        "Compare forecast accuracy on operator-approved history and validate calendar rights.",
    ),
    "013": (
        "S07-004",
        "Local sponsored impressions do not authorize outbound marketing. Verify consent at send time.",
    ),
    "014": (
        "S12-009",
        "Use approved signing identities and exercise update and revocation on physical devices.",
    ),
    "015": (
        "S11-002",
        "Local matching is confined to fixtures. Live aggregation requires a regulated partner and separate consent review.",
    ),
}


def delta(table, related, benchmark):
    rows = {r["requirement_id"]: r for r in table}
    review = []

    def add(source, name, feature, key, platform, scope, priority="", followup=""):
        req = rows[key]
        dependency = rows["REQ-" + followup] if followup else req
        review.append(
            dict(
                source=source,
                feature=name,
                scope=feature,
                requirement_id=key,
                stage=req["stage"],
                platform=platform,
                dependency_stages=dependency["depends_on_stages"] or "none",
                priority=priority or req["milestone_priority"],
                local_status=req["status"],
                evidence=req["test_ids"],
                review_requirement=dependency["requirement_id"],
                review_owner=dependency["owner"],
                next_check=dependency["blocker"]
                or "Independent acceptance of the linked scope is outstanding.",
                evidence_limit=scope,
                live_verified="no",
            )
        )

    for req in table:
        if req["status"] != "tested":
            add(
                req["requirement_id"],
                req["module"],
                req["requirement"],
                req["requirement_id"],
                req["platform"],
                req["blocker"],
            )
    for src in related:
        key = src["source_id"]
        if key == "B000":
            continue  # The twenty-nine specific benchmark areas follow.
        if key.startswith("GAP-"):
            linked, limit = FOLLOW_UP[key[4:]]
            add(
                key,
                src["name"],
                src["feature"],
                src["requirement_id"],
                src["target_platform"],
                limit,
                src["priority"],
                linked,
            )
        else:
            add(
                key,
                src["name"],
                src["feature"],
                src["requirement_id"],
                src["target_platform"],
                src["evidence_scope"],
                followup="S01-004",
            )
    for area in benchmark:
        add(
            "B000-" + area["area"].zfill(2),
            area["name"],
            area["reported_status"],
            area["requirement_id"],
            area["targets"],
            area["independent_status"] + ". " + area["observation"],
            followup="S01-002",
        )
    return sorted(review, key=lambda r: (int(r["stage"]), r["priority"], r["source"]))

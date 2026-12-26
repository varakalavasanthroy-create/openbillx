# Publication checklist

The existing [OpenBillX repository](https://github.com/varakalavasanthroy-create/openbillx) is public. The [draft change](https://github.com/varakalavasanthroy-create/openbillx/pull/4) targets main. No production release or store submission has been made by this change.

Before a release, confirm branch protection and required checks, review the developer-build blockers, verify third-party redistribution terms and the source manifest, configure private vulnerability reporting and establish operators for restore and incident response. Confirm signing ownership, app-store metadata and physical device results separately. Debug or simulator artifacts expire after seven days.

## Review before a release

Review the remote using `git remote get-url origin` privately and confirm the destination is varakalavasanthroy-create/openbillx. Inspect `gh repo view varakalavasanthroy-create/openbillx --json visibility,defaultBranchRef`, `gh api repos/varakalavasanthroy-create/openbillx/branches/main/protection`, `gh pr checks 4` and `git tag --list`. A permission error leaves protection unverified. Require reviewed checks on main and restrict force pushes. CI should keep read-only repository permissions, pinned actions and separate signing environments. Do not expose signing material on a pull request.

After review of the changelog, signed artifacts, source manifest, notices and independent approvals, request authorization for the specific commit, destination, version and visibility. For an approved release only, the proposed commands are `git tag -s "$VERSION" "$APPROVED_SHA" -m "$VERSION"`, `git push origin "refs/tags/$VERSION"` and `gh release create "$VERSION" --verify-tag --draft --notes-file CHANGELOG.md`. Review the draft contents and obtain the publication decision before making a release available. No tag, release, merge, visibility change or branch protection change is part of updating this draft PR.

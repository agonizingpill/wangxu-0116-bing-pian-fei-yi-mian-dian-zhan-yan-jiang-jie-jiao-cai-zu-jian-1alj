"""Authorize workshop and field-record commands by job role."""
from domain import events, manuals, program, props, samples, variants

ALL=("admin","operator","viewer")
DESK=("admin","operator")
ADMIN=("admin",)

OPERATIONS={
    "source-deposit":(manuals.deposit,ADMIN),
    "source-permission":(manuals.authorise,ADMIN),
    "source-catalogue":(manuals.catalogue,DESK),
    "source-ledger":(manuals.list_sources,DESK),
    "source-coverage":(manuals.phase_coverage,DESK),
    "prop-register":(props.register,ADMIN),
    "prop-attach":(props.attach,DESK),
    "prop-stock":(props.stock,ALL),
    "pack-group":(props.issue_group,DESK),
    "presenter-enroll":(program.credential,ADMIN),
    "presenter-status":(program.suspend,ADMIN),
    "station-book":(program.book,DESK),
    "station-advance":(program.advance,DESK),
    "station-status":(program.status,ALL),
    "presenter-free":(program.free_intervals,DESK),
    "pack-issue":(props.issue_one,DESK),
    "pack-inspect":(variants.inspect,ALL),
    "pack-collect":(variants.collect,DESK),
    "exposure":(events.expose,DESK),
    "decision":(events.decide,DESK),
    "exposure-status":(events.outcome,DESK),
    "pack-timeline":(events.timeline,DESK),
    "station-receipts":(events.receipts,DESK),
    "station-audit":(events.audit_station,DESK),
    "sample-freeze":(samples.freeze,ADMIN),
    "sample-summary":(samples.summary,DESK),
    "sample-page":(samples.page,DESK),
    "sample-compare":(samples.compare,DESK),
    "sample-holdout":(samples.historical_holdout,DESK),
}

NO_REPLAY={"pack-inspect","station-status","source-ledger","pack-timeline","exposure-status",
           "station-receipts","sample-summary","sample-page","sample-compare",
           "source-coverage","presenter-free","station-audit","sample-holdout","prop-stock"}

#!/usr/bin/env python3
"""Report a zero transfer fee for KiteGrams' internal-ledger wallet.

The stock desktop wallet calls engine preview_send/toncenter to price every
transfer. telesrv does not broadcast TON and its custodial addresses have no
on-chain state, so that preview fails and the send never reaches the
wallet.sendTransfer RPC that actually debits the ledger. The ledger charges no
network fee, so returning zero is both simpler and correct.
"""
from pathlib import Path
import sys

CALLBACK_OLD = """\t\t.operationId = transfersCollectible ? NewRecordId() : std::string(),
\t\t.done = std::move(done),
\t\t.feeOnly = isPrivate && !keyed,
"""
CALLBACK_NEW = """\t\t.operationId = transfersCollectible ? NewRecordId() : std::string(),
\t\t.done = nullptr, // KiteGrams: the zero-fee path below owns the callback.
\t\t.feeOnly = isPrivate && !keyed,
"""

ENQUEUE_OLD = """\t\trequest.args.amountNano = kCollectibleTransferAttachedNanos;
\t}
\tenqueuePreview(std::move(request));
}
"""
ENQUEUE_NEW = """\t\trequest.args.amountNano = kCollectibleTransferAttachedNanos;
\t}
\t// KiteGrams: telesrv debits its internal ledger and charges no TON fee.
\t// preview_send/toncenter has no state for these custodial addresses and
\t// used to fail before the ledger RPC could move any GRAM.
\tif (done) {
\t\tdone(FeeResult{ .feeNano = 0 });
\t}
\treturn;
}
"""


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_wallet_zero_fee.py <wallet_session.cpp>")
    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")
    if "KiteGrams: telesrv debits its internal ledger" in text:
        print("desktop zero-fee patch already applied")
        return
    for old, label in ((CALLBACK_OLD, "done callback"), (ENQUEUE_OLD, "enqueuePreview")):
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"expected one {label} anchor, found {count}")
    text = text.replace(CALLBACK_OLD, CALLBACK_NEW, 1)
    text = text.replace(ENQUEUE_OLD, ENQUEUE_NEW, 1)
    path.write_text(text, encoding="utf-8")
    print("patched desktop zero transfer fee")


if __name__ == "__main__":
    main()

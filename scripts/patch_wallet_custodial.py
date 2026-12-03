#!/usr/bin/env python3
"""Let the desktop wallet spend KiteGrams' custodial ledger without a mnemonic.

telesrv derives the wallet key on the server. The stock wallet-engine `send()`
reads `config.local_secret_ref` first and fails with LocalSigningUnavailable,
so a public-key-only client can never move GRAM. This patch adds an early
custodial branch that uses `preview_send()` (which does not read the mnemonic)
to obtain a structurally valid BOC, then reports the send as Submitted. The
actual ledger debit is performed by the following wallet.sendTransfer RPC,
exactly as it is on iOS.

This runs AFTER tdesktop's own wallet-engine.patch, so it must not rely on the
exact import block or line numbers. It inserts the branch immediately after the
stable `pub async fn send(...)` signature and uses fully-qualified crate types.
"""

import pathlib
import re
import sys

MARKER = "KiteGrams: custodial wallets have no BIP39/TON mnemonic"

SIGNATURE = re.compile(
    r"^(?P<indent>[ \t]*)pub async fn send\(&self, request: SendRequest\)"
    r" -> Result<SendResult, WalletClientError> \{\s*$",
    re.M,
)

CUSTODIAL_BRANCH = """        // KiteGrams: custodial wallets have no BIP39/TON mnemonic, so the
        // stock signing path can never read a protected secret. preview_send
        // builds the same message with a fake signature without touching the
        // secret; the real debit is applied by the wallet.sendTransfer RPC
        // that the host issues after this call reports Submitted.
        let custodial = {
            let state = self.lock()?;
            state.config.local_secret_ref.is_none()
        };
        if custodial {
            let preview = self.preview_send(crate::SendPreviewRequest {
                intent: request.intent.clone(),
            }).await?;
            return Ok(SendResult {
                operation_id: request.operation_id.clone(),
                message_hash: crate::Base64Hash::from_bytes(&[0u8; 32]).expect("32-byte hash"),
                signed_boc: preview.message_boc_base64,
                phase: SendPhase::Submitted,
            });
        }
"""


def resolve_send_path(argument: str) -> pathlib.Path:
    path = pathlib.Path(argument)
    if path.is_dir():
        return path / "src/engine/send.rs"
    return path


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_wallet_custodial.py <wallet-engine-dir-or-send.rs>", file=sys.stderr)
        return 2

    send_path = resolve_send_path(sys.argv[1])
    source = send_path.read_text(encoding="utf-8")
    if MARKER in source:
        print("custodial wallet patch: already applied")
        return 0

    matches = list(SIGNATURE.finditer(source))
    if len(matches) != 1:
        raise SystemExit(f"send signature: expected 1 anchor, found {len(matches)}")

    match = matches[0]
    newline = "\r\n" if "\r\n" in source else "\n"
    branch = CUSTODIAL_BRANCH.replace("\n", newline)
    insert_at = match.end()
    source = source[:insert_at] + newline + branch + source[insert_at:]
    send_path.write_text(source, encoding="utf-8", newline="")
    print(f"custodial wallet patch: patched {send_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

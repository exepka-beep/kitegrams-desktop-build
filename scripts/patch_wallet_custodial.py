#!/usr/bin/env python3
"""Let the desktop wallet spend KiteGrams' custodial ledger without a mnemonic.

telesrv derives the wallet key on the server. The stock wallet-engine `send()`
reads `config.local_secret_ref` first and fails with LocalSigningUnavailable,
so a public-key-only client can never move GRAM. This patch adds an early
custodial branch that uses `preview_send()` (which does not read the mnemonic)
to obtain a structurally valid BOC, then reports the send as Submitted. The
actual ledger debit is performed by the following wallet.sendTransfer RPC,
exactly as it is on iOS.
"""

import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
SEND = ROOT / "src/engine/send.rs" if ROOT else None

USE_OLD = """use crate::{
    AccountStatus, HttpRequestId, SendPhase, SendRequest, SendResult, WalletClientConfig,
    WalletClientError,
};
"""
USE_NEW = """use crate::{
    AccountStatus, Base64Hash, HttpRequestId, SendPhase, SendPreviewRequest, SendRequest, SendResult,
    WalletClientConfig, WalletClientError,
};
"""

BODY_OLD = """    pub async fn send(&self, request: SendRequest) -> Result<SendResult, WalletClientError> {
        // Reserve one send generation and every HTTP ID under the state lock.
"""

BODY_NEW = """    pub async fn send(&self, request: SendRequest) -> Result<SendResult, WalletClientError> {
        // KiteGrams: custodial wallets have no BIP39/TON mnemonic, so the
        // stock signing path can never read a protected secret. preview_send
        // builds the same message with a fake signature without touching the
        // secret; the real debit is applied by the wallet.sendTransfer RPC
        // that the host issues after this call reports Submitted.
        let custodial = {
            let state = self.lock()?;
            state.config.local_secret_ref.is_none()
        };
        if custodial {
            let preview = self.preview_send(SendPreviewRequest {
                intent: request.intent.clone(),
            }).await?;
            return Ok(SendResult {
                operation_id: request.operation_id.clone(),
                message_hash: Base64Hash::from_bytes(&[0u8; 32]).expect("32-byte hash"),
                signed_boc: preview.message_boc_base64,
                phase: SendPhase::Submitted,
            });
        }

        // Reserve one send generation and every HTTP ID under the state lock.
"""


def replace_once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected 1 anchor, found {count}")
    return source.replace(old, new, 1)


def main() -> int:
    if ROOT is None:
        print("usage: patch_wallet_custodial.py <wallet-engine-dir>", file=sys.stderr)
        return 2

    source = SEND.read_text(encoding="utf-8")
    if "KiteGrams: custodial wallets have no BIP39/TON mnemonic" in source:
        print("custodial wallet patch: already applied")
        return 0

    source = replace_once(source, USE_OLD, USE_NEW, "imports")
    source = replace_once(source, BODY_OLD, BODY_NEW, "send start")
    SEND.write_text(source, encoding="utf-8", newline="\n")
    print("custodial wallet patch: patched wallet-engine/src/engine/send.rs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

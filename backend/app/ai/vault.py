from .contracts import Fault


class WindowsVault:
    """Generic credentials scoped to the signed-in Windows user."""

    def delete(self, ref):
        try:
            import win32cred as cred

            cred.CredDelete(ref, cred.CRED_TYPE_GENERIC, 0)
        except Exception as exc:
            if getattr(exc, "winerror", None) != 1168:
                raise Fault(
                    "vault", "Không xóa được khóa Windows. Hãy thử lại.", 503
                ) from None

    def put(self, ref, key):
        try:
            import win32cred as cred

            cred.CredWrite(
                dict(
                    Type=cred.CRED_TYPE_GENERIC,
                    TargetName=ref,
                    UserName="ASF",
                    CredentialBlob=key,
                    Persist=cred.CRED_PERSIST_LOCAL_MACHINE,
                ),
                0,
            )
        except Exception:
            raise Fault(
                "vault", "Không thể ghi Windows Credential Manager.", 503
            ) from None

    def get(self, ref):
        try:
            import win32cred as cred

            return cred.CredRead(ref, cred.CRED_TYPE_GENERIC, 0)[
                "CredentialBlob"
            ].decode("utf-16-le")
        except Exception:
            raise Fault(
                "vault", "Hãy lưu lại khóa trong Windows Credential Manager.", 409
            ) from None

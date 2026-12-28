from __future__ import annotations

import base64
import json
import secrets
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from sdk.authz.model import AccessContext
from sdk.authz.util import sign_access_context

from util.constant import E2EOtherDefinitions as Project

from verifier.context import ConsoleResourceSetup, VerificationContext, payer_identity
from verifier.infra.s00_infrastructure import E2ES00InfrastructureVerifier as Infra


class E2ES15IdentityBoundaryVerifier:
    def __init__(self) -> None:
        self.key = secrets.token_urlsafe(32)
        self.signer = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def environment(self) -> dict[str, str]:
        public_key = self.signer.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return {
            "AUTHGUARD__AUTHZ__SCOPE_DELIVERY__DIRECT_CONTEXT_HMAC_KEY": self.key,
            "AUTHGUARD__SDK__AUTHZ__TOKEN_PUBLIC_KEY_BASE64": base64.b64encode(public_key).decode(),
        }

    @staticmethod
    def base64url(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    def signed(
        self, principal: str, *, key: str | None = None, ttl_seconds: int = 30,
        audience: str = "agentvault",
    ) -> dict[str, str]:
        now = int(time.time())
        scope = AccessContext.active(
            principal, "agentvault.prices.read",
            "urn:iam:e2e:agentvault:price:api/v1/admin/prices/price-realtime-news",
            ttl_seconds=ttl_seconds,
        )
        claims = {
            "iss": "authguard-authz", "aud": audience, "sub": principal,
            "principal_id": principal, "authguardOrigin": True, "exp": now + 30,
        }
        header = self.base64url(b'{"alg":"RS256","typ":"JWT"}')
        payload = self.base64url(json.dumps(claims).encode())
        message = f"{header}.{payload}"
        signature = self.signer.sign(message.encode(), padding.PKCS1v15(), hashes.SHA256())
        return {
            "Authorization": f"Bearer {message}.{self.base64url(signature)}",
            "x-authguard-context": sign_access_context(scope, key or self.key),
        }

    @staticmethod
    def http_boundary(
        context: VerificationContext, owner_headers: dict, outsider_headers: dict
    ) -> None:
        Infra.request(
            context, "GET", "/unsupported", expected=(404,), headers=owner_headers
        )
        intent = context.require("purchase")["evidence"].audit["outbound_intent_ids"][0]
        scenario = payer_identity(context.payer_language).scenario_id
        path = f"/payments/{intent}?scenario_id={scenario}"
        Infra.request(context, "GET", path, expected=(401,))
        for headers, expected in ((outsider_headers, 200), (owner_headers, 403)):
            Infra.request(context, "GET", path, expected=(expected,), headers=headers)
        context.state.setdefault("requests", []).append(
            {
                "transport": "http",
                "unknown_route": 404,
                "missing_context": 401,
                "cross_client": "denied",
            }
        )

    @staticmethod
    def deploy(context: VerificationContext) -> None:
        context.require("purchase")

    @staticmethod
    def init(context: VerificationContext) -> None:
        Infra.session(context)

    @staticmethod
    def verify(context: VerificationContext) -> str:
        fixture = E2ES15IdentityBoundaryVerifier()
        resources = ConsoleResourceSetup.load_agentvault_resources(
            Project.AGENTVAULT_CONFIG / "init.import.yaml"
        )
        merchant = next(
            s for s in resources["scenarios"] if s["id"] == "scenario-marketpulse-feed"
        )
        owner = next(
            c["auth_principal"]
            for c in resources["clients"]
            if c["id"] == merchant["client_id"]
        )
        outsider = next(
            c["auth_principal"]
            for c in resources["clients"]
            if c["id"] == payer_identity(context.payer_language).client_id
        )
        environment = fixture.environment()
        try:
            Infra.configure(context, {"server.authguard.enabled": True}, environment)
            path = "/admin/prices/price-realtime-news"
            Infra.request(context, "GET", path, expected=(401,))
            Infra.request(
                context,
                "GET",
                path,
                expected=(401,),
                headers=fixture.signed(owner, key=secrets.token_urlsafe(32)),
            )
            short_scope = fixture.signed(owner, ttl_seconds=2)
            time.sleep(2)
            Infra.request(context, "GET", path, expected=(401,), headers=short_scope)
            Infra.request(
                context, "GET", path, expected=(401,),
                headers=fixture.signed(owner, audience="another-application"),
            )
            Infra.request(context, "GET", path, headers=fixture.signed(owner))
            Infra.request(
                context,
                "GET",
                path,
                expected=(403,),
                headers=fixture.signed(outsider),
            )
            E2ES15IdentityBoundaryVerifier.http_boundary(
                context,
                fixture.signed(owner),
                fixture.signed(outsider),
            )
            conflicting = {
                **fixture.signed(owner),
                "x-authguard-scope-token": "ags_" + "a" * 43,
            }
            Infra.request(context, "GET", path, expected=(401,), headers=conflicting)
        finally:
            Infra.configure(
                context, {"server.authguard.enabled": False},
                dict.fromkeys(environment, ""),
            )
        Infra.request(context, "GET", "/admin/prices/price-realtime-news")
        return Infra.api_evidence(
            context,
            [
                "official SDK verifies the signed context and Gateway token audience",
                "missing, forged, expired and wrong-audience identity denied",
                "cross-client Price denied",
                "conflicting identity headers denied",
                "explicit open mode restored",
                "issuer setup: no AuthGuard IAM or gateway claim",
            ],
        )

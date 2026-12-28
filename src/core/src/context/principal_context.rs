use std::{future::ready, future::Future, sync::Arc};

use authguard_sdk_rust::sdk::authz::{AccessError, AuthguardAuthzClient, HttpHeaderAccessFilter};
use axum::{extract::FromRequestParts, http::request::Parts, http::HeaderMap, http::StatusCode};

use crate::{config::AuthGuardIntegrationConfig, Error, Result};

pub const UNRESTRICTED_PRINCIPAL: &str = "agentvault:internal:unrestricted";
const APPLICATION_ID: &str = "agentvault";

/// Authenticated caller used by the payment domain's Client/Scenario mappings.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct CallerPrincipal(Arc<str>);

impl CallerPrincipal {
    #[must_use]
    pub fn as_str(&self) -> &str {
        &self.0
    }

    fn trusted(value: &str) -> Option<Self> {
        let value = value.trim();
        (!value.is_empty() && value != UNRESTRICTED_PRINCIPAL && !value.chars().any(char::is_control))
            .then(|| Self(Arc::from(value)))
    }

    #[cfg(feature = "test-support")]
    #[must_use]
    pub fn for_test(value: &str) -> Option<Self> {
        Self::trusted(value)
    }

    #[must_use]
    pub(crate) fn unrestricted() -> Self {
        Self(Arc::from(UNRESTRICTED_PRINCIPAL))
    }
}

impl<S: Send + Sync> FromRequestParts<S> for CallerPrincipal {
    type Rejection = StatusCode;

    fn from_request_parts(
        parts: &mut Parts,
        _state: &S,
    ) -> impl Future<Output = std::result::Result<Self, Self::Rejection>> + Send {
        ready(parts.extensions.get::<Self>().cloned().ok_or(StatusCode::UNAUTHORIZED))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum PrincipalResolutionError {
    Invalid,
    Unavailable,
}

/// Maps an AuthGuard-verified request to a payment-domain principal.
#[derive(Clone, Debug)]
pub struct PrincipalContext {
    filter: Option<HttpHeaderAccessFilter>,
}

impl PrincipalContext {
    /// Initializes the `AuthGuard` SDK and binds Gateway tokens to `AgentVault`.
    ///
    /// # Errors
    /// Returns a configuration error if the `AuthGuard` SDK cannot initialize.
    pub fn from_config(config: &AuthGuardIntegrationConfig) -> Result<Self> {
        let filter = if config.enabled {
            let _ = rustls::crypto::aws_lc_rs::default_provider().install_default();
            let client = AuthguardAuthzClient::from_env()
                .and_then(|client| client.for_application(APPLICATION_ID))
                .map_err(|error| Error::Config(format!("AuthGuard SDK: {error}")))?;
            Some(client.for_http_filter())
        } else {
            None
        };
        Ok(Self { filter })
    }

    /// Extracts the principal from a verified `AuthGuard` access scope.
    ///
    /// # Errors
    /// Returns an authentication or scope-resolution failure.
    pub async fn resolve_request(
        &self,
        headers: &HeaderMap,
    ) -> std::result::Result<Option<CallerPrincipal>, PrincipalResolutionError> {
        let Some(filter) = &self.filter else {
            return Ok(Some(CallerPrincipal::unrestricted()));
        };
        let scope = filter.enter_headers(headers).await.map_err(|error| match error {
            AccessError::Resolver(_) => PrincipalResolutionError::Unavailable,
            _ => PrincipalResolutionError::Invalid,
        })?;
        scope
            .request_access()
            .map(|access| CallerPrincipal::trusted(&access.principal_id).ok_or(PrincipalResolutionError::Invalid))
            .transpose()
    }
}

#[cfg(test)]
#[path = "../../tests/util/principal_context_test.rs"]
mod tests;

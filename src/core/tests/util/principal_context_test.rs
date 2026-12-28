use super::*;
use authguard_sdk_rust::sdk::authz::HeaderAccessContextResolver;

#[tokio::test]
async fn standalone_identity_uses_the_internal_principal() {
    let context = PrincipalContext::from_config(&AuthGuardIntegrationConfig::default()).unwrap();
    let principal = context.resolve_request(&HeaderMap::new()).await.unwrap().unwrap();
    assert_eq!(principal.as_str(), UNRESTRICTED_PRINCIPAL);
}

#[tokio::test]
async fn integrated_identity_rejects_missing_and_invalid_scope() {
    let resolver = HeaderAccessContextResolver::new([42; 32]).unwrap();
    let context = PrincipalContext {
        filter: Some(HttpHeaderAccessFilter::new(vec![Arc::new(resolver)])),
    };
    let mut headers = HeaderMap::new();
    assert_eq!(context.resolve_request(&headers).await, Ok(None));
    headers.insert("x-authguard-context", "invalid".parse().unwrap());
    assert_eq!(
        context.resolve_request(&headers).await,
        Err(PrincipalResolutionError::Invalid)
    );
}

#[test]
fn external_identity_cannot_claim_the_internal_principal() {
    assert!(CallerPrincipal::trusted(UNRESTRICTED_PRINCIPAL).is_none());
}

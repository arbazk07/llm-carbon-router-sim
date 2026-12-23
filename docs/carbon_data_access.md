# Regional Carbon Data Access Check

Checked on 2026-11-13 against provider documentation.

## Preferred source: Electricity Maps academic access

The official academic-access page says approved users affiliated with an accredited institution may obtain API and CSV dataset access for noncommercial research/education. Academic signup uses an institutional email and requires activating an academic license. Historical API access covers sustainability signals including carbon intensity; the CSV dataset product also includes historical carbon intensity. Coverage varies by zone, signal, and granularity, so verify the three requested U.S. zones and May 2024 dates in the account before collection.

- [Academic access and availability](https://help.electricitymaps.com/en/articles/13168512-academic-data-access-and-availability)
- [Current API access and restrictions](https://help.electricitymaps.com/en/articles/13335550-how-can-i-access-the-electricity-maps-api-and-are-there-any-restrictions)
- [Past-range API reference](https://app.electricitymaps.com/docs/reference/carbon-intensity/past-range)
- Research use is noncommercial; attribution is required and academic data/API keys may not be redistributed. Review the account's applicable academic terms.
- A token with historical `past` endpoint access is required for the supplied v4 downloader. Store it locally and never include it in source, logs, or outputs.

The downloader parses the documented v4 `data` response array and retains provider fields for `emissionFactorType`, `flowTraced`, `isEstimated`, and `temporalGranularity`. It defaults to `direct` emissions because Electricity Maps defines that factor as operational; `lifecycle` also counts construction, fuel extraction, and disposal, outside the committed operational compute boundary.

- [Emission factor definitions](https://app.electricitymaps.com/docs/concepts/emission-factors)
- [Current past-range API reference](https://app.electricitymaps.com/docs/reference/carbon-intensity/past-range)

The first successful download used the API's lifecycle factor and is retained as superseded provenance only. The research input was then downloaded using direct operational factors, flow traced for consumption-based zone intensity, at 15-minute granularity. Both pulls are retained with independent manifests and checksums; only the direct-factor file is intended for the committed operational-carbon analysis. The parser regression test remains a documented-shape fixture, not a retrieved API response.

## Alternative checked: WattTime

WattTime provides historical Marginal Operating Emissions Rate (MOER) data in lb/MWh, which is a marginal measure and differs from Electricity Maps average carbon intensity. Its current Basic free plan is documented as providing full signal/endpoint access for one region (CAISO_NORTH), insufficient for the study design's 3–5 regions. Access to other regions may require an account upgrade. Changing from average to marginal carbon and/or reducing the study to one region would be a methodology change that requires explicit approval.

- [WattTime data plans](https://watttime.org/docs-dev/data-plans/)
- [WattTime API reference](https://legacy-docs.watttime.org/)

## Other public data considered

- NREL Cambium contains modeled hourly scenarios for possible future U.S. electricity systems, not actual historical grid-intensity observations for May 2024. Using it would change the data semantics and requires approval.
- EPA eGRID is a public annual regional emissions dataset. Annual values cannot support the study time-varying carbon-signal-staleness experiments by themselves.

## Current status

The user confirmed they are activating Electricity Maps academic access and placed the token in the ignored local `.env`. Historical carbon data has been retrieved for all three configured zones; see the request manifests in `data/raw/`. Confirm license terms/attribution before external distribution. No synthetic or mismatched carbon signal is used.

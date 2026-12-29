// Generated from checked-in schemas. Run pnpm api:generate; do not edit.
export interface paths {
    "/api/v1/analytics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Analytics */
        get: operations["analytics_api_v1_analytics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/assets/mappings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Mappings
         * @description Mappings ordered by identifier, optionally narrowed to one entity or listing.
         *
         *     Closed mappings are included, with their dates, so a listing can appear more than once.
         *     ``valid_on`` keeps those that may have held on a day; an unknown start passes.
         */
        get: operations["mappings_api_v1_assets_mappings_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/discovery": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Discovery */
        get: operations["discovery_api_v1_discovery_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Documents */
        get: operations["documents_api_v1_documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents/{document_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Document */
        get: operations["get_document_api_v1_documents__document_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents/{document_id}/acquisition": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Acquisition */
        get: operations["acquisition_api_v1_documents__document_id__acquisition_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents/{document_id}/intelligence": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Intelligence */
        get: operations["intelligence_api_v1_documents__document_id__intelligence_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents/{document_id}/similar": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Similar */
        get: operations["similar_api_v1_documents__document_id__similar_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documents/{document_id}/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Verify */
        post: operations["verify_api_v1_documents__document_id__verify_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/entities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Entities */
        get: operations["entities_api_v1_entities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/entities/{entity_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Entity */
        get: operations["entity_api_v1_entities__entity_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/entities/{entity_id}/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Entity Documents */
        get: operations["entity_documents_api_v1_entities__entity_id__documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Events */
        get: operations["events_api_v1_events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/events/{event_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Event */
        get: operations["event_api_v1_events__event_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/feed/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Documents
         * @description Signed documents after a position, oldest first, without article text.
         *
         *     Start with ``since`` or with neither parameter, then pass back ``resume_cursor``.
         *     It is always present, also when the page is empty, so the next sync resumes from it.
         *
         *     ``mapped`` keeps only documents linked to at least one instrument. ``scheme``,
         *     ``venue`` and ``identifier`` narrow that to matching listings and imply ``mapped``.
         *     A cursor belongs to the filters it was issued with.
         */
        get: operations["documents_api_v1_feed_documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/feed/keys": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Keys
         * @description The public key manifests are signed with. Pin it; a new key id means a rotation.
         */
        get: operations["keys_api_v1_feed_keys_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/feed/manifests/{manifest_hash}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Manifest
         * @description One signed manifest, as listed in a bundle's ``manifests``.
         *
         *     It holds records of ids and SHA-256 hashes only, the chain hashes, the key id and the
         *     signature, so a consumer can check a bundle without trusting the transport. See
         *     aegis.provenance.consumer for the procedure.
         */
        get: operations["manifest_api_v1_feed_manifests__manifest_hash__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingestion-runs/{workflow_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run */
        get: operations["get_run_api_v1_ingestion_runs__workflow_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingestions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Submit */
        post: operations["submit_api_v1_ingestions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingestions/batch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Submit Batch */
        post: operations["submit_batch_api_v1_ingestions_batch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingestions/{ingestion_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Ingestion */
        get: operations["get_ingestion_api_v1_ingestions__ingestion_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/provider-articles": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Article List */
        get: operations["article_list_api_v1_provider_articles_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/provider-runs/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Run */
        get: operations["get_run_api_v1_provider_runs__run_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Providers */
        get: operations["providers_api_v1_providers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/providers/fetch-all": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Fetch All */
        post: operations["fetch_all_api_v1_providers_fetch_all_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/providers/{provider}/fetch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Fetch */
        post: operations["fetch_api_v1_providers__provider__fetch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Documents */
        get: operations["documents_api_v1_search_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/security/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Audit Events */
        get: operations["audit_events_api_v1_security_audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/security/me": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Me */
        get: operations["me_api_v1_security_me_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/security/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Verify */
        post: operations["verify_api_v1_security_verify_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Sources */
        get: operations["sources_api_v1_sources_get"];
        put?: never;
        /** Create Source */
        post: operations["create_source_api_v1_sources_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Source */
        get: operations["get_source_api_v1_sources__source_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/system/info": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** System Info */
        get: operations["system_info_api_v1_system_info_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/topics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Topics */
        get: operations["topics_api_v1_topics_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/topics/{topic_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Topic */
        get: operations["topic_api_v1_topics__topic_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/topics/{topic_id}/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Topic Documents */
        get: operations["topic_documents_api_v1_topics__topic_id__documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/youtube-references": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Video List */
        get: operations["video_list_api_v1_youtube_references_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/youtube-references/refresh": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Refresh */
        post: operations["refresh_api_v1_youtube_references_refresh_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/youtube-references/{video_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Delete Video */
        delete: operations["delete_video_api_v1_youtube_references__video_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v2/documents/{document_id}/intelligence": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Intelligence V2
         * @description One document's analysis bundle, read contract v2. Document-level sentiment is left
         *     out (non-commercial models, docs/sentiment-licences.md); entity tone (N3g) stays.
         */
        get: operations["intelligence_v2_api_v2_documents__document_id__intelligence_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v2/documents/{document_id}/runs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Document Runs
         * @description Every signed run of one document, oldest first, with the analyses each signed.
         *
         *     A feed bundle is the latest run only. The last run at ``as_of`` is what the feed said
         *     about the document then. Without ``as_of``, now. The feed's rules hold: no article
         *     text, no publisher on hold, and only times for a withdrawn document.
         */
        get: operations["document_runs_api_v2_documents__document_id__runs_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v2/feed/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Documents V2
         * @description Read contract v2: the v1 feed's documents and positions, without sentiment, with
         *     ``links`` (company, ISIN, relevance, novelty), ``india_event`` and ``novelty``.
         *
         *     Parameters, paging and cursors are v1's; a v1 ``resume_cursor`` resumes here. The
         *     publisher hold applies as in v1. See docs/feed.md, "Contract v2".
         */
        get: operations["documents_v2_api_v2_feed_documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ready": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ready */
        get: operations["ready_ready_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AnalysisResult */
        AnalysisResult: {
            /** Analysis Id */
            analysis_id: string;
            /**
             * Analysis Type
             * @enum {string}
             */
            analysis_type: "topic" | "sentiment" | "entity_extraction" | "entity_resolution" | "entity_link" | "india_event" | "novelty" | "embedding" | "event_extraction" | "event_classification";
            /**
             * Available At
             * Format: date-time
             */
            available_at: string;
            /** Configuration Hash */
            configuration_hash: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Document Id */
            document_id: string;
            /** Model Name */
            model_name: string;
            /** Model Version */
            model_version: string;
            /** Outputs */
            outputs: (components["schemas"]["TopicResult"] | components["schemas"]["SentimentResult"] | components["schemas"]["EntityExtractionResult"] | components["schemas"]["EntityResolutionResult"] | components["schemas"]["EntityLinkResult"] | components["schemas"]["IndiaEventResult"] | components["schemas"]["NoveltyResult"] | components["schemas"]["EmbeddingResult"] | components["schemas"]["EventExtractionResult"] | components["schemas"]["EventClassificationResult"])[];
            /** Provider */
            provider: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** AnalyticsReport */
        AnalyticsReport: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Classified Count */
            classified_count: number;
            /** Coverage */
            coverage: components["schemas"]["CoverageBucket"][];
            /**
             * End
             * Format: date-time
             */
            end: string;
            /** Limitations */
            limitations: string[];
            /** Models */
            models: components["schemas"]["ModelDistribution"][];
            /** Models Other Count */
            models_other_count: number;
            /** No Assessment Count */
            no_assessment_count: number;
            /** Population Count */
            population_count: number;
            /** Selection Policy */
            selection_policy: string;
            /** Sentiment */
            sentiment: components["schemas"]["SentimentDistribution"][];
            /** Source Id */
            source_id?: string | null;
            /** Sources */
            sources: components["schemas"]["SourceDistribution"][];
            /** Sources Other Count */
            sources_other_count: number;
            /**
             * Start
             * Format: date-time
             */
            start: string;
            /**
             * Time Basis
             * @enum {string}
             */
            time_basis: "published_at" | "first_seen_at";
            /** Topic Id */
            topic_id?: string | null;
            /** Unknown Time Count */
            unknown_time_count: number;
        };
        /** ApiErrorEnvelope */
        ApiErrorEnvelope: {
            error: components["schemas"]["ErrorDetail"];
        };
        /** ArticleEvidence */
        ArticleEvidence: {
            /**
             * Acquired At
             * Format: date-time
             */
            acquired_at: string;
            /** Article Url */
            article_url?: string | null;
            /** Author */
            author?: string | null;
            /**
             * Content Kind
             * @enum {string}
             */
            content_kind: "provider excerpt" | "headline only";
            /** Image Url */
            image_url?: string | null;
            /**
             * Provider
             * @enum {string}
             */
            provider: "newsdata" | "gnews" | "newsapi" | "gdelt" | "youtube" | "nse_filings" | "bse_filings" | "rss";
            /** Provider Item Id */
            provider_item_id?: string | null;
            /** Publisher Name */
            publisher_name?: string | null;
            /** Video Url */
            video_url?: string | null;
        };
        /** AssetMapping */
        AssetMapping: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Entity Id */
            entity_id: string;
            /** Identifier */
            identifier: string;
            /** Mapping Id */
            mapping_id: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /**
             * Scheme
             * @enum {string}
             */
            scheme: "exchange_symbol" | "isin" | "provider_id";
            /**
             * Valid From
             * @description First day the mapping held, in the exchange's calendar. Null: unknown.
             */
            valid_from?: string | null;
            /**
             * Valid To
             * @description First day the mapping no longer held. Null: no end has been seen.
             */
            valid_to?: string | null;
            /** Venue */
            venue?: string | null;
        };
        /** AuditEvent */
        AuditEvent: {
            /** Action */
            action: string;
            /** Actor Hash */
            actor_hash?: string | null;
            /** Event Id */
            event_id: string;
            /**
             * Occurred At
             * Format: date-time
             */
            occurred_at: string;
            /**
             * Outcome
             * @default attempt
             */
            outcome: string;
            /**
             * Request Id
             * @default
             */
            request_id: string;
            /** Subject Hash */
            subject_hash?: string | null;
        };
        /** BatchRequest */
        BatchRequest: {
            /** Items */
            items: components["schemas"]["IngestionRequest"][];
        };
        /** CollectionResponse[AssetMapping] */
        CollectionResponse_AssetMapping_: {
            /** Data */
            data: components["schemas"]["AssetMapping"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[AuditEvent] */
        CollectionResponse_AuditEvent_: {
            /** Data */
            data: components["schemas"]["AuditEvent"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[Entity] */
        CollectionResponse_Entity_: {
            /** Data */
            data: components["schemas"]["Entity"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[NewsDocument] */
        CollectionResponse_NewsDocument_: {
            /** Data */
            data: components["schemas"]["NewsDocument"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[NewsEvent] */
        CollectionResponse_NewsEvent_: {
            /** Data */
            data: components["schemas"]["NewsEvent"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[ProviderArticleView] */
        CollectionResponse_ProviderArticleView_: {
            /** Data */
            data: components["schemas"]["ProviderArticleView"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[SimilarDocument] */
        CollectionResponse_SimilarDocument_: {
            /** Data */
            data: components["schemas"]["SimilarDocument"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[Source] */
        CollectionResponse_Source_: {
            /** Data */
            data: components["schemas"]["Source"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CollectionResponse[YouTubeReference] */
        CollectionResponse_YouTubeReference_: {
            /** Data */
            data: components["schemas"]["YouTubeReference"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** CoverageBucket */
        CoverageBucket: {
            /** Classified Count */
            classified_count: number;
            /**
             * Day
             * Format: date
             */
            day: string;
            /** Document Count */
            document_count: number;
        };
        /** CursorPagination */
        CursorPagination: {
            /**
             * Has More
             * @default false
             */
            has_more: boolean;
            /** Next Cursor */
            next_cursor?: string | null;
        };
        /** DependencyStatus */
        DependencyStatus: {
            /**
             * Name
             * @enum {string}
             */
            name: "postgres" | "redis" | "object_storage" | "temporal";
            /** Ready */
            ready: boolean;
        };
        /** DocumentDiscoveryItem */
        DocumentDiscoveryItem: {
            document: components["schemas"]["NewsDocument"];
            source: components["schemas"]["Source"];
        };
        /** DocumentIntelligence */
        DocumentIntelligence: {
            /** Analyses */
            analyses: components["schemas"]["AnalysisResult"][];
            document: components["schemas"]["NewsDocument"];
            /** Entities */
            entities: components["schemas"]["Entity"][];
            /** Events */
            events: components["schemas"]["NewsEvent"][];
            /** Media */
            media: components["schemas"]["MediaAsset"][];
            /** Mentions */
            mentions: components["schemas"]["EntityMention"][];
            /** Provenance */
            provenance: components["schemas"]["ProvenanceRecord"][];
            source: components["schemas"]["Source"];
        };
        /**
         * DocumentIntelligenceV2
         * @description Read contract v2: v1's bundle without sentiment analyses (and their provenance),
         *     plus the typed ``links``, ``india_event`` and ``novelty`` of the latest analyses, and
         *     the feed's market timing fields.
         */
        DocumentIntelligenceV2: {
            /** Analyses */
            analyses: components["schemas"]["AnalysisResult"][];
            document: components["schemas"]["NewsDocument"];
            /** Entities */
            entities: components["schemas"]["Entity"][];
            /** Events */
            events: components["schemas"]["NewsEvent"][];
            india_event: components["schemas"]["FeedIndiaEvent"] | null;
            /** Links */
            links: components["schemas"]["FeedLink"][];
            /** Media */
            media: components["schemas"]["MediaAsset"][];
            /** Mentions */
            mentions: components["schemas"]["EntityMention"][];
            novelty: components["schemas"]["FeedNovelty"] | null;
            /**
             * Observed Lag Seconds
             * @description first_seen_at minus published_at. Negative when the source's time is after Aegis saw the item. Null without a published_at.
             */
            observed_lag_seconds?: number | null;
            /** Provenance */
            provenance: components["schemas"]["ProvenanceRecord"][];
            /**
             * Session
             * @description NSE session at the later of published_at and first_seen_at. Null when that year's holidays are unknown.
             */
            session?: ("pre_open" | "regular" | "post_close" | "non_trading_day") | null;
            source: components["schemas"]["Source"];
            /**
             * Stale On Arrival
             * @description Whether the observed lag is above 48 hours. Null without a published_at.
             */
            stale_on_arrival?: boolean | null;
            /**
             * Tradable From
             * @description First full-session NSE open (09:15 IST) after the later of published_at and first_seen_at. Null when finding it needs a year whose holidays are unknown.
             */
            tradable_from?: string | null;
        };
        /** EmbeddingResult */
        EmbeddingResult: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "embedding";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Values */
            values: number[];
        };
        /** Entity */
        Entity: {
            /** Canonical Name */
            canonical_name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Entity Id */
            entity_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "organization" | "person" | "location" | "other";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** EntityExtractionResult */
        EntityExtractionResult: {
            /** Confidence */
            confidence: number;
            /** End Offset */
            end_offset: number;
            /** Predicted Kind */
            predicted_kind?: ("organization" | "person" | "location" | "other") | null;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "entity_extraction";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Start Offset */
            start_offset: number;
            /** Surface */
            surface: string;
        };
        /**
         * EntityLinkResult
         * @description One entity a document is about, its ISIN when listed, and how central it is.
         *
         *     ``relevance`` runs from 0 (a passing mention) to 100 (the story's subject), as in
         *     professional news analytics; consumers usually keep 75 and above. ``basis`` says
         *     where the entity was found: the filing's own company, the headline, or only the
         *     body. ``method`` says how it was linked.
         */
        EntityLinkResult: {
            /**
             * Basis
             * @enum {string}
             */
            basis: "filing" | "headline" | "body";
            /** Entity Id */
            entity_id: string;
            /** Isin */
            isin?: string | null;
            /** Mentions */
            mentions: number;
            /**
             * Method
             * @enum {string}
             */
            method: "scrip_code" | "company_name" | "symbol" | "headline_name" | "resolution";
            /** Relevance */
            relevance: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "entity_link";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** EntityMention */
        EntityMention: {
            /** Analysis Id */
            analysis_id?: string | null;
            /** Document Id */
            document_id: string;
            /** End Offset */
            end_offset: number;
            /** Entity Id */
            entity_id?: string | null;
            /**
             * Evidence Kind
             * @enum {string}
             */
            evidence_kind: "fact" | "model_output";
            /** Mention Id */
            mention_id: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Start Offset */
            start_offset: number;
            /** Surface */
            surface: string;
        };
        /** EntityResolutionResult */
        EntityResolutionResult: {
            /** Confidence */
            confidence: number;
            /** Entity Id */
            entity_id: string | null;
            /** Mention Id */
            mention_id: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "entity_resolution";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /**
         * ErrorCode
         * @enum {string}
         */
        ErrorCode: "INVALID_ARGUMENT" | "UNAUTHORIZED" | "FORBIDDEN" | "NOT_FOUND" | "CONFLICT" | "RATE_LIMITED" | "SOURCE_UNAVAILABLE" | "PROCESSING_FAILED" | "INTEGRITY_FAILED" | "INTERNAL_ERROR";
        /** ErrorDetail */
        ErrorDetail: {
            code: components["schemas"]["ErrorCode"];
            /** Message */
            message: string;
            /** Request Id */
            request_id: string;
        };
        /** EventClassificationResult */
        EventClassificationResult: {
            /** Confidence */
            confidence: number;
            /** Event Id */
            event_id: string;
            /** Event Revision */
            event_revision: number;
            /** Label */
            label: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "event_classification";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** EventExtractionResult */
        EventExtractionResult: {
            /** Confidence */
            confidence: number;
            /** Document Id */
            document_id: string;
            /** Evidence Text */
            evidence_text: string;
            /** Occurred At */
            occurred_at?: string | null;
            /** Proposed Event Type */
            proposed_event_type: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "event_extraction";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** FeedDocument */
        FeedDocument: {
            /**
             * Available At
             * Format: date-time
             */
            available_at: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Document Id */
            document_id: string;
            /**
             * First Seen At
             * Format: date-time
             */
            first_seen_at: string;
            /**
             * Ingested At
             * Format: date-time
             */
            ingested_at: string;
            /** Ingestion Id */
            ingestion_id: string;
            /** Language */
            language: string | null;
            /**
             * Last Signed At
             * Format: date-time
             */
            last_signed_at: string;
            /** Published At */
            published_at: string | null;
            /** Revision */
            revision: number;
            /** Source Id */
            source_id: string;
            /** Title */
            title: string;
            /** Url */
            url: string | null;
        };
        /**
         * FeedEntity
         * @description An entity the document resolved to, mapped to a listing or not.
         *
         *     A consumer keeps these and joins them to the mapping list itself, so a mapping added
         *     after the document was delivered still applies to it.
         */
        FeedEntity: {
            /** Canonical Name */
            canonical_name: string;
            /** Confidence */
            confidence: number;
            /** Entity Id */
            entity_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "organization" | "person" | "location" | "other";
            /** Resolution Analysis Id */
            resolution_analysis_id: string;
        };
        /** FeedEvent */
        FeedEvent: {
            /** Analysis Id */
            analysis_id: string | null;
            /**
             * Available At
             * Format: date-time
             */
            available_at: string;
            /** Confidence */
            confidence: number | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Event Id */
            event_id: string;
            /** Event Type */
            event_type: string | null;
            /**
             * Evidence Kind
             * @enum {string}
             */
            evidence_kind: "fact" | "model_output";
            /** Occurred At */
            occurred_at: string | null;
            /** Revision */
            revision: number;
        };
        /**
         * FeedIndiaEvent
         * @description The document's event type from India taxonomy v2 (docs/event-taxonomy.md).
         */
        FeedIndiaEvent: {
            /** Analysis Id */
            analysis_id: string;
            /** Category */
            category?: string | null;
            /** Confidence */
            confidence: number;
            /**
             * Label
             * @enum {string}
             */
            label: "results" | "guidance" | "order_win" | "acquisition_merger" | "fund_raise" | "dividend" | "buyback" | "bonus_split" | "rating_change" | "management_change" | "pledge" | "insider_trade" | "bulk_block_deal" | "regulatory_action" | "litigation" | "plant_disruption" | "sector_policy" | "board_meeting" | "routine" | "other";
            /**
             * Rule
             * @enum {string}
             */
            rule: "exchange_feed" | "exchange_category" | "keywords";
        };
        /** FeedInstrument */
        FeedInstrument: {
            /** Canonical Name */
            canonical_name: string;
            /** Confidence */
            confidence: number;
            /** Entity Id */
            entity_id: string;
            /** Identifier */
            identifier: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "organization" | "person" | "location" | "other";
            /** Mapping Id */
            mapping_id: string;
            /** Resolution Analysis Id */
            resolution_analysis_id: string;
            /**
             * Scheme
             * @enum {string}
             */
            scheme: "exchange_symbol" | "isin" | "provider_id";
            /** Venue */
            venue: string | null;
        };
        /** FeedItem */
        FeedItem: {
            /** Analyses */
            analyses: components["schemas"]["AnalysisResult"][];
            document: components["schemas"]["FeedDocument"];
            /** Entities */
            entities: components["schemas"]["FeedEntity"][];
            /** Events */
            events: components["schemas"]["FeedEvent"][];
            /** Instruments */
            instruments: components["schemas"]["FeedInstrument"][];
            /** Manifests */
            manifests: components["schemas"]["FeedManifest"][];
            source: components["schemas"]["Source"];
            withdrawal?: components["schemas"]["FeedWithdrawal"] | null;
        };
        /**
         * FeedItemV2
         * @description A v2 bundle: v1's fields, without sentiment, plus ``links``, ``india_event`` and
         *     ``novelty``. The canonical ``entity_link``, ``india_event`` and ``novelty`` analyses
         *     are in ``analyses`` too, so a consumer can check them against the signed manifest.
         *     The market timing fields are derived from the document's times and are not signed.
         */
        FeedItemV2: {
            /** Analyses */
            analyses: components["schemas"]["AnalysisResult"][];
            document: components["schemas"]["FeedDocument"];
            /** Entities */
            entities: components["schemas"]["FeedEntity"][];
            /** Events */
            events: components["schemas"]["FeedEvent"][];
            india_event: components["schemas"]["FeedIndiaEvent"] | null;
            /** Instruments */
            instruments: components["schemas"]["FeedInstrument"][];
            /** Links */
            links: components["schemas"]["FeedLink"][];
            /** Manifests */
            manifests: components["schemas"]["FeedManifest"][];
            novelty: components["schemas"]["FeedNovelty"] | null;
            /**
             * Observed Lag Seconds
             * @description first_seen_at minus published_at. Negative when the source's time is after Aegis saw the item. Null without a published_at.
             */
            observed_lag_seconds?: number | null;
            /**
             * Session
             * @description NSE session at the later of published_at and first_seen_at. Null when that year's holidays are unknown.
             */
            session?: ("pre_open" | "regular" | "post_close" | "non_trading_day") | null;
            source: components["schemas"]["Source"];
            /**
             * Stale On Arrival
             * @description Whether the observed lag is above 48 hours. Null without a published_at.
             */
            stale_on_arrival?: boolean | null;
            /**
             * Tradable From
             * @description First full-session NSE open (09:15 IST) after the later of published_at and first_seen_at. Null when finding it needs a year whose holidays are unknown.
             */
            tradable_from?: string | null;
            withdrawal?: components["schemas"]["FeedWithdrawal"] | null;
        };
        /** FeedKey */
        FeedKey: {
            /**
             * Algorithm
             * @constant
             */
            algorithm: "Ed25519";
            /** Key Id */
            key_id: string;
            /** Public Key Pem */
            public_key_pem: string;
        };
        /** FeedKeysResponse */
        FeedKeysResponse: {
            /** Data */
            data: components["schemas"]["FeedKey"][];
            meta: components["schemas"]["ResponseMeta"];
        };
        /**
         * FeedLink
         * @description One company the document is about, from the ``entity_link`` analysis.
         *
         *     ``relevance`` runs from 0 (a passing mention) to 100 (the story's subject); keep 75
         *     and above for "about this company". ``novelty`` is this company's novelty for the
         *     story (100 for the first story, halving with each earlier one), when scored.
         *     ``available_at`` is when the ``entity_link`` analysis that made the link was available:
         *     a reader that must not look ahead drops links with a later one.
         */
        FeedLink: {
            /** Analysis Id */
            analysis_id: string;
            /**
             * Available At
             * Format: date-time
             */
            available_at: string;
            /**
             * Basis
             * @enum {string}
             */
            basis: "filing" | "headline" | "body";
            /** Canonical Name */
            canonical_name: string | null;
            /** Earlier */
            earlier?: number | null;
            /** Entity Id */
            entity_id: string;
            /** Isin */
            isin?: string | null;
            /** Mentions */
            mentions: number;
            /**
             * Method
             * @enum {string}
             */
            method: "scrip_code" | "company_name" | "symbol" | "headline_name" | "resolution";
            /** Novelty */
            novelty?: number | null;
            /** Relevance */
            relevance: number;
            sentiment?: components["schemas"]["FeedTone"] | null;
        };
        /** FeedManifest */
        FeedManifest: {
            /** Key Id */
            key_id: string;
            /** Manifest Hash */
            manifest_hash: string;
            /**
             * Signed At
             * Format: date-time
             */
            signed_at: string;
        };
        /**
         * FeedNovelty
         * @description The document's near-duplicate cluster and novelty (docs/event-taxonomy.md).
         */
        FeedNovelty: {
            /** Analysis Id */
            analysis_id: string;
            /** Cluster Id */
            cluster_id: string;
            /** Duplicate Of */
            duplicate_of?: string | null;
            /** Earlier */
            earlier: number;
            /** Novelty */
            novelty: number;
            /** Similarity */
            similarity?: number | null;
        };
        /**
         * FeedOutcome
         * @description One feed's poll in a run: HTTP status (304 means unchanged), items read and kept.
         *
         *     ``items`` is ``kept`` + ``excluded`` (the feed file leaves them out on purpose) +
         *     ``skipped`` (malformed) + ``dropped`` (over the feed's limit).
         */
        FeedOutcome: {
            /**
             * Coverage
             * @description Share of the items meant to be kept that were. None when no items were read.
             */
            readonly coverage: number | null;
            /**
             * Dropped
             * @default 0
             */
            dropped: number;
            /** Error */
            error?: string | null;
            /**
             * Excluded
             * @default 0
             */
            excluded: number;
            /** Feed */
            feed: string;
            /**
             * Items
             * @default 0
             */
            items: number;
            /**
             * Kept
             * @default 0
             */
            kept: number;
            /**
             * Skipped
             * @default 0
             */
            skipped: number;
            /** Status */
            status?: number | null;
        };
        /** FeedResponse */
        FeedResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Data */
            data: components["schemas"]["FeedItem"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
            /** Resume Cursor */
            resume_cursor: string;
        };
        /** FeedResponseV2 */
        FeedResponseV2: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Data */
            data: components["schemas"]["FeedItemV2"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
            /** Resume Cursor */
            resume_cursor: string;
        };
        /**
         * FeedRun
         * @description One signed run of a document: the analyses it signed and v2's fields from them.
         *
         *     The feed served exactly this from ``manifest.signed_at`` until the next run was signed.
         */
        FeedRun: {
            /** Analyses */
            analyses: components["schemas"]["AnalysisResult"][];
            india_event: components["schemas"]["FeedIndiaEvent"] | null;
            /** Links */
            links: components["schemas"]["FeedLink"][];
            manifest: components["schemas"]["FeedManifest"];
            novelty: components["schemas"]["FeedNovelty"] | null;
        };
        /**
         * FeedRunsResponse
         * @description A document's signed runs up to ``as_of``, oldest first.
         */
        FeedRunsResponse: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Data */
            data: components["schemas"]["FeedRun"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
            withdrawal?: components["schemas"]["FeedWithdrawal"] | null;
        };
        /**
         * FeedTone
         * @description This company's tone in the item, from the entity tone model (N3g).
         *
         *     ``score`` is P(positive) minus P(negative), from -1 to 1; ``confidence`` is the
         *     chosen label's probability. ``model`` names the base it was trained from.
         *     Absent when the stage is off or the company is named only in the body.
         */
        FeedTone: {
            /** Analysis Id */
            analysis_id: string;
            /** Confidence */
            confidence: number;
            /**
             * Label
             * @enum {string}
             */
            label: "negative" | "neutral" | "positive";
            /** Model */
            model: string;
            /** Score */
            score: number;
        };
        /**
         * FeedWithdrawal
         * @description The document was withdrawn. Delete what you hold for it.
         */
        FeedWithdrawal: {
            /** Reason */
            reason: string;
            /**
             * Withdrawn At
             * Format: date-time
             */
            withdrawn_at: string;
        };
        /** FetchOptions */
        FetchOptions: {
            /** Country */
            country?: ("in" | "us") | null;
            /**
             * Limit
             * @default 3
             */
            limit: number;
            /**
             * Query
             * @default technology
             */
            query: string;
            /**
             * Retry Failed
             * @default false
             */
            retry_failed: boolean;
        };
        /** HealthStatus */
        HealthStatus: {
            /**
             * Status
             * @default ok
             * @constant
             */
            status: "ok";
        };
        /** IdentityResponse */
        IdentityResponse: {
            /** Kind */
            kind: string;
            /** Roles */
            roles: string[];
            /** Scopes */
            scopes: string[];
            /** Subject */
            subject: string;
        };
        /**
         * IndiaEventResult
         * @description An event type from India taxonomy v2 (docs/event-taxonomy.md).
         *
         *     ``rule`` says where the label came from: the exchange feed itself (results, board
         *     meetings, insider trading), the exchange's category for the filing, or keyword rules
         *     over the headline and summary. ``category`` keeps the exchange's own text.
         */
        IndiaEventResult: {
            /** Category */
            category?: string | null;
            /** Confidence */
            confidence: number;
            /**
             * Label
             * @enum {string}
             */
            label: "results" | "guidance" | "order_win" | "acquisition_merger" | "fund_raise" | "dividend" | "buyback" | "bonus_split" | "rating_change" | "management_change" | "pledge" | "insider_trade" | "bulk_block_deal" | "regulatory_action" | "litigation" | "plant_disruption" | "sector_policy" | "board_meeting" | "routine" | "other";
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "india_event";
            /**
             * Rule
             * @enum {string}
             */
            rule: "exchange_feed" | "exchange_category" | "keywords";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** IngestionRequest */
        IngestionRequest: {
            /** Content Base64 */
            content_base64: string;
            /**
             * Content Type
             * @default text/plain
             * @enum {string}
             */
            content_type: "text/plain" | "text/html" | "application/json";
            /**
             * Correlation Id
             * @default local-ingestion
             */
            correlation_id: string;
            /** First Seen At */
            first_seen_at?: string | null;
            /** Idempotency Key */
            idempotency_key: string;
            /** Language */
            language?: string | null;
            /**
             * Media
             * @default []
             */
            media: components["schemas"]["MediaInput"][];
            /** Published At */
            published_at?: string | null;
            /** Source Id */
            source_id: string;
            /** Source Url */
            source_url?: string | null;
            /** Title */
            title?: string | null;
        };
        /** MediaAsset */
        MediaAsset: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Ingestion Id */
            ingestion_id: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "image" | "audio" | "video" | "attachment";
            /** Media Id */
            media_id: string;
            object: components["schemas"]["ObjectReference"];
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** MediaInput */
        MediaInput: {
            /** Content Base64 */
            content_base64: string;
            /**
             * Content Type
             * @enum {string}
             */
            content_type: "image/png" | "image/jpeg" | "application/pdf" | "text/plain";
            /**
             * Kind
             * @enum {string}
             */
            kind: "image" | "attachment";
        };
        /** ModelDistribution */
        ModelDistribution: {
            /** Document Count */
            document_count: number;
            /** Model Name */
            model_name: string;
            /** Model Version */
            model_version: string;
            /** Provider */
            provider: string;
        };
        /** ModelIdentity */
        ModelIdentity: {
            /** Configuration Hash */
            configuration_hash: string;
            /** Model Name */
            model_name: string;
            /** Model Version */
            model_version: string;
            /** Provider */
            provider: string;
        };
        /** NewsDocument */
        NewsDocument: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Document Id */
            document_id: string;
            /**
             * First Seen At
             * Format: date-time
             */
            first_seen_at: string;
            /**
             * Ingested At
             * Format: date-time
             */
            ingested_at: string;
            /** Ingestion Id */
            ingestion_id: string;
            /** Language */
            language?: string | null;
            /** Published At */
            published_at?: string | null;
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Source Id */
            source_id: string;
            /** Text */
            text: string;
            /** Title */
            title: string;
        };
        /** NewsEvent */
        NewsEvent: {
            /** Analysis Id */
            analysis_id?: string | null;
            /**
             * Available At
             * Format: date-time
             */
            available_at: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Document Ids */
            document_ids: string[];
            /**
             * Entity Ids
             * @default []
             */
            entity_ids: string[];
            /** Event Id */
            event_id: string;
            /**
             * Evidence Kind
             * @enum {string}
             */
            evidence_kind: "fact" | "model_output";
            /** Occurred At */
            occurred_at?: string | null;
            /**
             * Revision
             * @default 1
             */
            revision: number;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Summary */
            summary: string;
        };
        /**
         * NoveltyResult
         * @description Near-duplicate cluster and novelty, for the document or for one linked entity.
         *
         *     The row without ``entity_id`` is the document's: its cluster, the earlier document it
         *     nearly duplicates and how similar they are. ``earlier`` counts stories in the 24 hours
         *     before this one that tell the same story; ``novelty`` is 100 for the first and halves
         *     with each.
         */
        NoveltyResult: {
            /** Cluster Id */
            cluster_id: string;
            /** Duplicate Of */
            duplicate_of?: string | null;
            /** Earlier */
            earlier: number;
            /** Entity Id */
            entity_id?: string | null;
            /** Novelty */
            novelty: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "novelty";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Similarity */
            similarity?: number | null;
        };
        /** ObjectReference */
        ObjectReference: {
            /** Bucket */
            bucket: string;
            /** Content Type */
            content_type: string;
            /** Key */
            key: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Sha256 */
            sha256: string;
            /** Size Bytes */
            size_bytes: number;
        };
        /** ProvenanceRecord */
        ProvenanceRecord: {
            /** Analysis Id */
            analysis_id?: string | null;
            /** Content Hash */
            content_hash: string;
            /** Input Ids */
            input_ids: string[];
            /** Operation */
            operation: string;
            /** Provenance Id */
            provenance_id: string;
            /**
             * Recorded At
             * Format: date-time
             */
            recorded_at: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Subject Id */
            subject_id: string;
        };
        /** ProviderArticleView */
        ProviderArticleView: {
            /**
             * Acquired At
             * Format: date-time
             */
            acquired_at: string;
            /** Article Id */
            article_id: string;
            /** Document Id */
            document_id?: string | null;
            /**
             * Evidence
             * @default []
             */
            evidence: components["schemas"]["ArticleEvidence"][];
            /** Published At */
            published_at?: string | null;
            /** Source Id */
            source_id: string;
            /** Title */
            title: string;
            /** Workflow Id */
            workflow_id?: string | null;
        };
        /** ProviderOutcome */
        ProviderOutcome: {
            /**
             * Deferred
             * @default 0
             */
            deferred: number;
            /**
             * Duplicates
             * @default 0
             */
            duplicates: number;
            /** Error */
            error?: string | null;
            /**
             * Feeds
             * @default []
             */
            feeds: components["schemas"]["FeedOutcome"][];
            /**
             * Fetched
             * @default 0
             */
            fetched: number;
            /**
             * Images
             * @default 0
             */
            images: number;
            /**
             * Provider
             * @enum {string}
             */
            provider: "newsdata" | "gnews" | "newsapi" | "gdelt" | "youtube" | "nse_filings" | "bse_filings" | "rss";
            /**
             * Requests
             * @default 0
             */
            requests: number;
            /**
             * Skipped
             * @default 0
             */
            skipped: number;
            /**
             * Status
             * @enum {string}
             */
            status: "submitted" | "disabled" | "failed";
            /**
             * Submitted
             * @default 0
             */
            submitted: number;
            /**
             * Videos
             * @default 0
             */
            videos: number;
            /**
             * Workflow Ids
             * @default []
             */
            workflow_ids: string[];
        };
        /** ProviderRun */
        ProviderRun: {
            /** Completed At */
            completed_at?: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Outcomes
             * @default []
             */
            outcomes: components["schemas"]["ProviderOutcome"][];
            /** Run Id */
            run_id: string;
            /**
             * Status
             * @enum {string}
             */
            status: "running" | "submitted" | "interrupted";
            /**
             * Workflow Statuses
             * @default {}
             */
            workflow_statuses: {
                [key: string]: string;
            };
        };
        /** ProviderStatus */
        ProviderStatus: {
            /** Enabled */
            enabled: boolean;
            /**
             * Mode
             * @default manual local development
             */
            mode: string;
            /**
             * Provider
             * @enum {string}
             */
            provider: "newsdata" | "gnews" | "newsapi" | "gdelt" | "youtube";
        };
        /** RawIngestion */
        RawIngestion: {
            /**
             * First Seen At
             * Format: date-time
             */
            first_seen_at: string;
            /** Idempotency Key */
            idempotency_key: string;
            /**
             * Ingested At
             * Format: date-time
             */
            ingested_at: string;
            /** Ingestion Id */
            ingestion_id: string;
            object: components["schemas"]["ObjectReference"];
            /** Published At */
            published_at?: string | null;
            /** Raw Object Id */
            raw_object_id: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Source Id */
            source_id: string;
            /** Source Url */
            source_url?: string | null;
        };
        /** ReadinessStatus */
        ReadinessStatus: {
            /** Dependencies */
            dependencies: components["schemas"]["DependencyStatus"][];
            /**
             * Status
             * @enum {string}
             */
            status: "ready" | "not_ready";
        };
        /** ResponseMeta */
        ResponseMeta: {
            /**
             * Api Version
             * @default v1
             * @enum {string}
             */
            api_version: "v1" | "v2";
            /** Request Id */
            request_id: string;
        };
        /** SentimentDistribution */
        SentimentDistribution: {
            /** Document Count */
            document_count: number;
            /**
             * Label
             * @enum {string}
             */
            label: "positive" | "neutral" | "negative" | "mixed";
        };
        /**
         * SentimentResult
         * @description A sentiment prediction. The analysis's ``model_name`` says how far to trust it.
         *
         *     ``lexicon-sentiment``, the document-level sentiment of the v1 feed, counts words from a
         *     fixed list. It is a baseline (macro-F1 0.39 on 16 cases) and must not be used as a
         *     research feature. ``aegis-tone/...`` is the entity tone model of read contract v2.
         */
        SentimentResult: {
            /** Confidence */
            confidence: number;
            /** Entity Id */
            entity_id?: string | null;
            /**
             * Label
             * @enum {string}
             */
            label: "positive" | "neutral" | "negative" | "mixed";
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "sentiment";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Score */
            score: number;
        };
        /** SignedManifest */
        SignedManifest: {
            /** Chain Hashes */
            chain_hashes: string[];
            /** Key Id */
            key_id: string;
            /** Records */
            records: components["schemas"]["ProvenanceRecord"][];
            /** Signature */
            signature: string;
            /**
             * Version
             * @default aegis-provenance-1
             */
            version: string;
        };
        /** SimilarDocument */
        SimilarDocument: {
            /** Distance */
            distance: number;
            document: components["schemas"]["NewsDocument"];
            /** Model Name */
            model_name: string;
        };
        /** SingleResponse[AnalyticsReport] */
        SingleResponse_AnalyticsReport_: {
            data: components["schemas"]["AnalyticsReport"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[DocumentIntelligenceV2] */
        SingleResponse_DocumentIntelligenceV2_: {
            data: components["schemas"]["DocumentIntelligenceV2"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[DocumentIntelligence] */
        SingleResponse_DocumentIntelligence_: {
            data: components["schemas"]["DocumentIntelligence"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[Entity] */
        SingleResponse_Entity_: {
            data: components["schemas"]["Entity"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[HealthStatus] */
        SingleResponse_HealthStatus_: {
            data: components["schemas"]["HealthStatus"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[IdentityResponse] */
        SingleResponse_IdentityResponse_: {
            data: components["schemas"]["IdentityResponse"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[NewsDocument] */
        SingleResponse_NewsDocument_: {
            data: components["schemas"]["NewsDocument"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[NewsEvent] */
        SingleResponse_NewsEvent_: {
            data: components["schemas"]["NewsEvent"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[ProviderRun] */
        SingleResponse_ProviderRun_: {
            data: components["schemas"]["ProviderRun"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[RawIngestion] */
        SingleResponse_RawIngestion_: {
            data: components["schemas"]["RawIngestion"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[ReadinessStatus] */
        SingleResponse_ReadinessStatus_: {
            data: components["schemas"]["ReadinessStatus"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[SignedManifest] */
        SingleResponse_SignedManifest_: {
            data: components["schemas"]["SignedManifest"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[Source] */
        SingleResponse_Source_: {
            data: components["schemas"]["Source"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[SystemInfo] */
        SingleResponse_SystemInfo_: {
            data: components["schemas"]["SystemInfo"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[TopicSummary] */
        SingleResponse_TopicSummary_: {
            data: components["schemas"]["TopicSummary"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[VerificationResult] */
        SingleResponse_VerificationResult_: {
            data: components["schemas"]["VerificationResult"];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[dict[str, Any]] */
        SingleResponse_dict_str__Any__: {
            /** Data */
            data: {
                [key: string]: unknown;
            };
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[dict[str, int]] */
        SingleResponse_dict_str__int__: {
            /** Data */
            data: {
                [key: string]: number;
            };
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[dict[str, str]] */
        SingleResponse_dict_str__str__: {
            /** Data */
            data: {
                [key: string]: string;
            };
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[tuple[ArticleEvidence, ...]] */
        SingleResponse_tuple_ArticleEvidence__________: {
            /** Data */
            data: components["schemas"]["ArticleEvidence"][];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SingleResponse[tuple[ProviderStatus, ...]] */
        SingleResponse_tuple_ProviderStatus__________: {
            /** Data */
            data: components["schemas"]["ProviderStatus"][];
            meta: components["schemas"]["ResponseMeta"];
        };
        /** SnapshotCollectionResponse[DocumentDiscoveryItem] */
        SnapshotCollectionResponse_DocumentDiscoveryItem_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Data */
            data: components["schemas"]["DocumentDiscoveryItem"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** SnapshotCollectionResponse[TopicMembership] */
        SnapshotCollectionResponse_TopicMembership_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Data */
            data: components["schemas"]["TopicMembership"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** SnapshotCollectionResponse[TopicSummary] */
        SnapshotCollectionResponse_TopicSummary_: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Data */
            data: components["schemas"]["TopicSummary"][];
            meta: components["schemas"]["ResponseMeta"];
            pagination: components["schemas"]["CursorPagination"];
        };
        /** Source */
        Source: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Kind
             * @enum {string}
             */
            kind: "feed" | "api" | "upload" | "web";
            /** Name */
            name: string;
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
            /** Source Id */
            source_id: string;
            /** Url */
            url?: string | null;
        };
        /** SourceCreate */
        SourceCreate: {
            /**
             * Kind
             * @enum {string}
             */
            kind: "feed" | "api" | "upload" | "web";
            /** Name */
            name: string;
            /** Url */
            url?: string | null;
        };
        /** SourceDistribution */
        SourceDistribution: {
            /** Document Count */
            document_count: number;
            /** Name */
            name: string;
            /** Source Id */
            source_id: string;
        };
        /** SystemInfo */
        SystemInfo: {
            /**
             * Architecture
             * @default modular monolith + background workers
             * @constant
             */
            architecture: "modular monolith + background workers";
            /**
             * Name
             * @default AegisNews
             * @constant
             */
            name: "AegisNews";
            /**
             * Stage
             * @default foundation
             * @constant
             */
            stage: "foundation";
            /** Version */
            version: string;
        };
        /** TopicMembership */
        TopicMembership: {
            /** Analysis Id */
            analysis_id: string;
            /**
             * Available At
             * Format: date-time
             */
            available_at: string;
            /** Confidence */
            confidence: number;
            document: components["schemas"]["NewsDocument"];
            model: components["schemas"]["ModelIdentity"];
            source: components["schemas"]["Source"];
        };
        /** TopicResult */
        TopicResult: {
            /** Confidence */
            confidence: number;
            /** Label */
            label: string;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            result_type: "topic";
            /**
             * Schema Version
             * @default 1
             * @constant
             */
            schema_version: "1";
        };
        /** TopicSummary */
        TopicSummary: {
            /**
             * As Of
             * Format: date-time
             */
            as_of: string;
            /** Document Count */
            document_count: number;
            /**
             * First Available At
             * Format: date-time
             */
            first_available_at: string;
            /** Label */
            label: string;
            /**
             * Latest Available At
             * Format: date-time
             */
            latest_available_at: string;
            model: components["schemas"]["ModelIdentity"];
            /** Selection Policy */
            selection_policy: string;
            /** Topic Id */
            topic_id: string;
        };
        /** VerificationRequest */
        VerificationRequest: {
            /** Contents */
            contents: {
                [key: string]: string;
            };
            manifest: components["schemas"]["SignedManifest"];
        };
        /** VerificationResult */
        VerificationResult: {
            /** Chain Valid */
            chain_valid: boolean;
            /** Content Verified */
            content_verified: boolean;
            /** Reason */
            reason: string;
            /** Signature Valid */
            signature_valid: boolean;
            /** Valid */
            valid: boolean;
        };
        /** YouTubeReference */
        YouTubeReference: {
            /** Channel Id */
            channel_id: string;
            /** Channel Title */
            channel_title: string;
            /**
             * Expires At
             * Format: date-time
             */
            expires_at: string;
            /**
             * Last Refreshed At
             * Format: date-time
             */
            last_refreshed_at?: string;
            /** Published At */
            published_at?: string | null;
            /** Thumbnail Url */
            thumbnail_url?: string | null;
            /** Title */
            title: string;
            /** Video Id */
            video_id: string;
            /** Youtube Url */
            youtube_url: string;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    analytics_api_v1_analytics_get: {
        parameters: {
            query: {
                start: string;
                end: string;
                as_of?: string | null;
                time_basis?: "published_at" | "first_seen_at";
                source_id?: string | null;
                topic_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_AnalyticsReport_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    mappings_api_v1_assets_mappings_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
                valid_on?: string | null;
                entity_id?: string | null;
                scheme?: ("exchange_symbol" | "isin" | "provider_id") | null;
                venue?: string | null;
                identifier?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_AssetMapping_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    discovery_api_v1_discovery_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
                order?: "published_at" | "first_seen_at";
                q?: string;
                source_id?: string | null;
                topic_id?: string | null;
                start?: string | null;
                end?: string | null;
                time_basis?: "published_at" | "first_seen_at";
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SnapshotCollectionResponse_DocumentDiscoveryItem_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    documents_api_v1_documents_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
                q?: string;
                source_id?: string | null;
                entity_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_NewsDocument_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    get_document_api_v1_documents__document_id__get: {
        parameters: {
            query?: {
                as_of?: string | null;
            };
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_NewsDocument_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    acquisition_api_v1_documents__document_id__acquisition_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_tuple_ArticleEvidence__________"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    intelligence_api_v1_documents__document_id__intelligence_get: {
        parameters: {
            query?: {
                as_of?: string | null;
            };
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_DocumentIntelligence_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    similar_api_v1_documents__document_id__similar_get: {
        parameters: {
            query?: {
                limit?: number;
                as_of?: string | null;
            };
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_SimilarDocument_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    verify_api_v1_documents__document_id__verify_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_VerificationResult_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    entities_api_v1_entities_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_Entity_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    entity_api_v1_entities__entity_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                entity_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_Entity_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    entity_documents_api_v1_entities__entity_id__documents_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
            };
            header?: never;
            path: {
                entity_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_NewsDocument_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    events_api_v1_events_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_NewsEvent_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    event_api_v1_events__event_id__get: {
        parameters: {
            query?: {
                as_of?: string | null;
                revision?: number | null;
            };
            header?: never;
            path: {
                event_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_NewsEvent_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    documents_api_v1_feed_documents_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                since?: string | null;
                mapped?: boolean;
                scheme?: ("exchange_symbol" | "isin" | "provider_id") | null;
                venue?: string | null;
                identifier?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FeedResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    keys_api_v1_feed_keys_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FeedKeysResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    manifest_api_v1_feed_manifests__manifest_hash__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                manifest_hash: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_SignedManifest_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    get_run_api_v1_ingestion_runs__workflow_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                workflow_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_dict_str__Any__"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    submit_api_v1_ingestions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["IngestionRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_dict_str__str__"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    submit_batch_api_v1_ingestions_batch_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BatchRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_dict_str__Any__"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    get_ingestion_api_v1_ingestions__ingestion_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ingestion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_RawIngestion_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    article_list_api_v1_provider_articles_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_ProviderArticleView_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    get_run_api_v1_provider_runs__run_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_ProviderRun_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    providers_api_v1_providers_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_tuple_ProviderStatus__________"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    fetch_all_api_v1_providers_fetch_all_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FetchOptions"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_ProviderRun_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    fetch_api_v1_providers__provider__fetch_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                provider: "newsdata" | "gnews" | "newsapi" | "gdelt" | "youtube";
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FetchOptions"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_ProviderRun_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    documents_api_v1_search_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
                q?: string;
                source_id?: string | null;
                entity_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_NewsDocument_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    audit_events_api_v1_security_audit_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_AuditEvent_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    me_api_v1_security_me_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_IdentityResponse_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    verify_api_v1_security_verify_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VerificationRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_VerificationResult_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    sources_api_v1_sources_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_Source_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    create_source_api_v1_sources_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SourceCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_Source_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    get_source_api_v1_sources__source_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_Source_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    system_info_api_v1_system_info_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_SystemInfo_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    topics_api_v1_topics_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
                q?: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SnapshotCollectionResponse_TopicSummary_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    topic_api_v1_topics__topic_id__get: {
        parameters: {
            query?: {
                as_of?: string | null;
            };
            header?: never;
            path: {
                topic_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_TopicSummary_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    topic_documents_api_v1_topics__topic_id__documents_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
            };
            header?: never;
            path: {
                topic_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SnapshotCollectionResponse_TopicMembership_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    video_list_api_v1_youtube_references_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CollectionResponse_YouTubeReference_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    refresh_api_v1_youtube_references_refresh_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_dict_str__int__"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    delete_video_api_v1_youtube_references__video_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                video_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_dict_str__str__"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    intelligence_v2_api_v2_documents__document_id__intelligence_get: {
        parameters: {
            query?: {
                as_of?: string | null;
            };
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_DocumentIntelligenceV2_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    document_runs_api_v2_documents__document_id__runs_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                as_of?: string | null;
            };
            header?: never;
            path: {
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FeedRunsResponse"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    documents_v2_api_v2_feed_documents_get: {
        parameters: {
            query?: {
                limit?: number;
                cursor?: string | null;
                since?: string | null;
                mapped?: boolean;
                scheme?: ("exchange_symbol" | "isin" | "provider_id") | null;
                venue?: string | null;
                identifier?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FeedResponseV2"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_HealthStatus_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
    ready_ready_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SingleResponse_ReadinessStatus_"];
                };
            };
            /** @description Unprocessable Entity */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Internal Server Error */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
            /** @description Service Unavailable */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ApiErrorEnvelope"];
                };
            };
        };
    };
}

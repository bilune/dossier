SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: pgcrypto; Type: EXTENSION; Schema: -; Owner: -
--

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;


--
-- Name: EXTENSION pgcrypto; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON EXTENSION pgcrypto IS 'cryptographic functions';


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: api_keys; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.api_keys (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    token_digest character varying NOT NULL,
    prefix character varying NOT NULL,
    revoked_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: ar_internal_metadata; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.ar_internal_metadata (
    key character varying NOT NULL,
    value character varying,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: check_runs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.check_runs (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    check_code character varying NOT NULL,
    state character varying DEFAULT 'pending'::character varying NOT NULL,
    outcome character varying,
    reason_code character varying,
    evidence_refs jsonb DEFAULT '[]'::jsonb NOT NULL,
    attempt integer DEFAULT 1 NOT NULL,
    next_run_at timestamp(6) without time zone,
    completed_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    inputs jsonb DEFAULT '[]'::jsonb NOT NULL,
    evaluated_inputs jsonb,
    CONSTRAINT check_runs_outcome CHECK (((outcome)::text = ANY (ARRAY[('pass'::character varying)::text, ('fail'::character varying)::text, ('warn'::character varying)::text, ('unverified'::character varying)::text]))),
    CONSTRAINT check_runs_state CHECK (((state)::text = ANY (ARRAY[('pending'::character varying)::text, ('running'::character varying)::text, ('completed'::character varying)::text])))
);


--
-- Name: connector_breakers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.connector_breakers (
    connector character varying NOT NULL,
    state character varying DEFAULT 'closed'::character varying NOT NULL,
    consecutive_failures integer DEFAULT 0 NOT NULL,
    opened_at timestamp with time zone,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT connector_breakers_state CHECK (((state)::text = ANY (ARRAY[('closed'::character varying)::text, ('open'::character varying)::text, ('half_open'::character varying)::text])))
);


--
-- Name: connector_health; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.connector_health (
    connector character varying NOT NULL,
    healthy boolean NOT NULL,
    latency_ms integer NOT NULL,
    detail character varying NOT NULL,
    checked_at timestamp with time zone NOT NULL
);


--
-- Name: connector_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.connector_tasks (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    capability character varying NOT NULL,
    country character varying NOT NULL,
    identifiers jsonb NOT NULL,
    idempotency_key character varying NOT NULL,
    deadline_at timestamp(6) without time zone NOT NULL,
    trace_context jsonb DEFAULT '{}'::jsonb NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    claimed_at timestamp(6) without time zone,
    completed_at timestamp(6) without time zone,
    connector character varying,
    outcome character varying,
    result jsonb,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    check_run_id uuid,
    collected_at timestamp(6) without time zone,
    use character varying DEFAULT 'decision'::character varying NOT NULL,
    run_generation integer DEFAULT 1 NOT NULL,
    CONSTRAINT connector_tasks_status CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('running'::character varying)::text, ('done'::character varying)::text]))),
    CONSTRAINT connector_tasks_use CHECK (((use)::text = ANY (ARRAY[('decision'::character varying)::text, ('prefill'::character varying)::text, ('monitoring'::character varying)::text])))
);


--
-- Name: decisions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.decisions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    outcome character varying NOT NULL,
    rule_pack character varying NOT NULL,
    pack_version character varying NOT NULL,
    policy_id character varying NOT NULL,
    policy_version integer NOT NULL,
    auto_approve boolean NOT NULL,
    evaluated_at timestamp(6) without time zone NOT NULL,
    checks jsonb NOT NULL,
    inputs_sha256 character varying NOT NULL,
    blockers jsonb DEFAULT '[]'::jsonb NOT NULL,
    rfi_items jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_at timestamp(6) without time zone NOT NULL,
    rfi_allowed boolean DEFAULT false NOT NULL,
    CONSTRAINT decisions_outcome CHECK (((outcome)::text = ANY (ARRAY[('approved'::character varying)::text, ('rejected'::character varying)::text, ('needs_review'::character varying)::text, ('pending_rfi'::character varying)::text])))
);


--
-- Name: documents; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.documents (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    document_type character varying NOT NULL,
    sha256 character varying NOT NULL,
    byte_size integer NOT NULL,
    content bytea NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp(6) without time zone,
    validation jsonb,
    extraction jsonb,
    settled_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    superseded_at timestamp(6) without time zone,
    CONSTRAINT documents_status CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('extracted'::character varying)::text, ('rejected'::character varying)::text, ('failed'::character varying)::text])))
);


--
-- Name: entities; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.entities (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    country character varying NOT NULL,
    primary_identifier character varying NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: facts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.facts (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    subject character varying NOT NULL,
    field character varying NOT NULL,
    value jsonb,
    country_ext jsonb DEFAULT '{}'::jsonb NOT NULL,
    scope character varying NOT NULL,
    tenant_id uuid,
    source character varying NOT NULL,
    snapshot_sha256 character varying,
    confidence numeric(4,3) NOT NULL,
    observed_at timestamp(6) without time zone NOT NULL,
    recorded_at timestamp(6) without time zone NOT NULL,
    connector_task_id uuid,
    superseded_by_id uuid,
    document_id uuid,
    document_span jsonb,
    CONSTRAINT facts_documents_are_tenant CHECK (((document_id IS NULL) OR ((scope)::text = 'tenant'::text))),
    CONSTRAINT facts_scope CHECK (((((scope)::text = 'public'::text) AND (tenant_id IS NULL)) OR (((scope)::text = 'tenant'::text) AND (tenant_id IS NOT NULL))))
);


--
-- Name: idempotency_keys; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.idempotency_keys (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    key character varying NOT NULL,
    request_digest character varying NOT NULL,
    response_status integer,
    response_body text,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: identifiers; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.identifiers (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    subject_type character varying NOT NULL,
    subject_id uuid NOT NULL,
    scheme character varying NOT NULL,
    value character varying NOT NULL,
    scope character varying NOT NULL,
    tenant_id uuid,
    created_at timestamp(6) without time zone NOT NULL,
    CONSTRAINT identifiers_scope CHECK (((((scope)::text = 'public'::text) AND (tenant_id IS NULL)) OR (((scope)::text = 'tenant'::text) AND (tenant_id IS NOT NULL)))),
    CONSTRAINT identifiers_subject_type CHECK (((subject_type)::text = ANY (ARRAY[('entity'::character varying)::text, ('person'::character varying)::text])))
);


--
-- Name: mirror_current; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mirror_current (
    source character varying NOT NULL,
    load_id bigint NOT NULL,
    swapped_at timestamp with time zone NOT NULL
);


--
-- Name: mirror_loads; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mirror_loads (
    id bigint NOT NULL,
    source character varying NOT NULL,
    status character varying DEFAULT 'loading'::character varying NOT NULL,
    snapshot_sha256 character varying,
    snapshot_operation character varying,
    snapshot_content_type character varying,
    snapshot_blob_key character varying,
    connector_version character varying,
    fetched_at timestamp with time zone,
    source_date date,
    record_count integer,
    error character varying,
    started_at timestamp with time zone NOT NULL,
    finished_at timestamp with time zone,
    CONSTRAINT mirror_loads_ready_has_snapshot CHECK ((((status)::text <> 'ready'::text) OR ((snapshot_sha256 IS NOT NULL) AND (snapshot_blob_key IS NOT NULL)))),
    CONSTRAINT mirror_loads_status CHECK (((status)::text = ANY (ARRAY[('loading'::character varying)::text, ('ready'::character varying)::text, ('failed'::character varying)::text])))
);


--
-- Name: mirror_loads_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.mirror_loads_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: mirror_loads_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.mirror_loads_id_seq OWNED BY public.mirror_loads.id;


--
-- Name: mirror_records; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.mirror_records (
    load_id bigint NOT NULL,
    kind character varying NOT NULL,
    key character varying NOT NULL,
    data jsonb NOT NULL
);


--
-- Name: outbox_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.outbox_events (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    event_type character varying NOT NULL,
    subject_id uuid NOT NULL,
    payload jsonb NOT NULL,
    published_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: persons; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.persons (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    country character varying NOT NULL,
    primary_identifier character varying NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: rate_buckets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rate_buckets (
    key character varying NOT NULL,
    tokens double precision NOT NULL,
    refilled_at timestamp with time zone NOT NULL
);


--
-- Name: relationships; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.relationships (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    kind character varying NOT NULL,
    entity_id uuid NOT NULL,
    holder_type character varying NOT NULL,
    holder_id uuid NOT NULL,
    name character varying,
    role character varying,
    percentage numeric(7,4),
    powers jsonb DEFAULT '[]'::jsonb NOT NULL,
    valid_from date,
    valid_to date,
    fact_id uuid NOT NULL,
    scope character varying NOT NULL,
    tenant_id uuid,
    source character varying NOT NULL,
    observed_at timestamp(6) without time zone NOT NULL,
    CONSTRAINT relationships_holder_type CHECK (((holder_type)::text = ANY (ARRAY[('entity'::character varying)::text, ('person'::character varying)::text]))),
    CONSTRAINT relationships_kind CHECK (((kind)::text = ANY (ARRAY[('officer'::character varying)::text, ('owner'::character varying)::text, ('attorney'::character varying)::text]))),
    CONSTRAINT relationships_scope CHECK (((((scope)::text = 'public'::text) AND (tenant_id IS NULL)) OR (((scope)::text = 'tenant'::text) AND (tenant_id IS NOT NULL))))
);


--
-- Name: resolution_proposals; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.resolution_proposals (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    kind character varying NOT NULL,
    entity_id uuid NOT NULL,
    person_id uuid NOT NULL,
    name character varying NOT NULL,
    score numeric(4,3) NOT NULL,
    fact_id uuid NOT NULL,
    scope character varying NOT NULL,
    tenant_id uuid,
    created_at timestamp(6) without time zone NOT NULL,
    CONSTRAINT resolution_proposals_kind CHECK (((kind)::text = ANY (ARRAY[('officer'::character varying)::text, ('owner'::character varying)::text, ('attorney'::character varying)::text]))),
    CONSTRAINT resolution_proposals_scope CHECK (((((scope)::text = 'public'::text) AND (tenant_id IS NULL)) OR (((scope)::text = 'tenant'::text) AND (tenant_id IS NOT NULL))))
);


--
-- Name: reviews; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.reviews (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    rfi_id uuid,
    action character varying NOT NULL,
    reason text NOT NULL,
    reviewer character varying NOT NULL,
    channel character varying NOT NULL,
    previous_status character varying NOT NULL,
    created_at timestamp(6) without time zone NOT NULL,
    CONSTRAINT reviews_action CHECK (((action)::text = ANY (ARRAY[('approve'::character varying)::text, ('reject'::character varying)::text, ('request_information'::character varying)::text]))),
    CONSTRAINT reviews_attributed CHECK (((length(btrim(reason)) > 0) AND (length(btrim((reviewer)::text)) > 0))),
    CONSTRAINT reviews_channel CHECK (((channel)::text = ANY (ARRAY[('console'::character varying)::text, ('api'::character varying)::text])))
);


--
-- Name: rfis; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rfis (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    submission_id uuid NOT NULL,
    decision_id uuid,
    status character varying DEFAULT 'open'::character varying NOT NULL,
    opened_by character varying NOT NULL,
    items jsonb NOT NULL,
    document_ids jsonb DEFAULT '[]'::jsonb NOT NULL,
    expires_at timestamp(6) without time zone NOT NULL,
    answered_at timestamp(6) without time zone,
    expired_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    CONSTRAINT rfis_opened_by CHECK (((opened_by)::text = ANY (ARRAY[('rule'::character varying)::text, ('analyst'::character varying)::text]))),
    CONSTRAINT rfis_status CHECK (((status)::text = ANY (ARRAY[('open'::character varying)::text, ('answered'::character varying)::text, ('expired'::character varying)::text])))
);


--
-- Name: schema_migrations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schema_migrations (
    version character varying NOT NULL
);


--
-- Name: solid_queue_batch_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_batch_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    batch_id bigint NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_batch_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_batch_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_batch_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_batch_executions_id_seq OWNED BY public.solid_queue_batch_executions.id;


--
-- Name: solid_queue_batches; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_batches (
    id bigint NOT NULL,
    active_job_batch_id character varying,
    description character varying,
    on_finish text,
    on_success text,
    on_failure text,
    metadata text,
    total_jobs integer DEFAULT 0 NOT NULL,
    completed_jobs integer DEFAULT 0 NOT NULL,
    failed_jobs integer DEFAULT 0 NOT NULL,
    enqueued_at timestamp(6) without time zone,
    finished_at timestamp(6) without time zone,
    failed_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_batches_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_batches_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_batches_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_batches_id_seq OWNED BY public.solid_queue_batches.id;


--
-- Name: solid_queue_blocked_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_blocked_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    queue_name character varying NOT NULL,
    priority integer DEFAULT 0 NOT NULL,
    concurrency_key character varying NOT NULL,
    expires_at timestamp(6) without time zone NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_blocked_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_blocked_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_blocked_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_blocked_executions_id_seq OWNED BY public.solid_queue_blocked_executions.id;


--
-- Name: solid_queue_claimed_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_claimed_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    process_id bigint,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_claimed_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_claimed_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_claimed_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_claimed_executions_id_seq OWNED BY public.solid_queue_claimed_executions.id;


--
-- Name: solid_queue_failed_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_failed_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    error text,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_failed_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_failed_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_failed_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_failed_executions_id_seq OWNED BY public.solid_queue_failed_executions.id;


--
-- Name: solid_queue_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_jobs (
    id bigint NOT NULL,
    queue_name character varying NOT NULL,
    class_name character varying NOT NULL,
    arguments text,
    priority integer DEFAULT 0 NOT NULL,
    active_job_id character varying,
    scheduled_at timestamp(6) without time zone,
    finished_at timestamp(6) without time zone,
    concurrency_key character varying,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    batch_id bigint
);


--
-- Name: solid_queue_jobs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_jobs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_jobs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_jobs_id_seq OWNED BY public.solid_queue_jobs.id;


--
-- Name: solid_queue_pauses; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_pauses (
    id bigint NOT NULL,
    queue_name character varying NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_pauses_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_pauses_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_pauses_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_pauses_id_seq OWNED BY public.solid_queue_pauses.id;


--
-- Name: solid_queue_processes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_processes (
    id bigint NOT NULL,
    kind character varying NOT NULL,
    last_heartbeat_at timestamp(6) without time zone NOT NULL,
    supervisor_id bigint,
    pid integer NOT NULL,
    hostname character varying,
    metadata text,
    created_at timestamp(6) without time zone NOT NULL,
    name character varying NOT NULL
);


--
-- Name: solid_queue_processes_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_processes_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_processes_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_processes_id_seq OWNED BY public.solid_queue_processes.id;


--
-- Name: solid_queue_ready_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_ready_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    queue_name character varying NOT NULL,
    priority integer DEFAULT 0 NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_ready_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_ready_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_ready_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_ready_executions_id_seq OWNED BY public.solid_queue_ready_executions.id;


--
-- Name: solid_queue_recurring_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_recurring_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    task_key character varying NOT NULL,
    run_at timestamp(6) without time zone NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_recurring_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_recurring_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_recurring_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_recurring_executions_id_seq OWNED BY public.solid_queue_recurring_executions.id;


--
-- Name: solid_queue_recurring_tasks; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_recurring_tasks (
    id bigint NOT NULL,
    key character varying NOT NULL,
    schedule character varying NOT NULL,
    command character varying(2048),
    class_name character varying,
    arguments text,
    queue_name character varying,
    priority integer DEFAULT 0,
    static boolean DEFAULT true NOT NULL,
    description text,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_recurring_tasks_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_recurring_tasks_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_recurring_tasks_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_recurring_tasks_id_seq OWNED BY public.solid_queue_recurring_tasks.id;


--
-- Name: solid_queue_scheduled_executions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_scheduled_executions (
    id bigint NOT NULL,
    job_id bigint NOT NULL,
    queue_name character varying NOT NULL,
    priority integer DEFAULT 0 NOT NULL,
    scheduled_at timestamp(6) without time zone NOT NULL,
    created_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_scheduled_executions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_scheduled_executions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_scheduled_executions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_scheduled_executions_id_seq OWNED BY public.solid_queue_scheduled_executions.id;


--
-- Name: solid_queue_semaphores; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.solid_queue_semaphores (
    id bigint NOT NULL,
    key character varying NOT NULL,
    value integer DEFAULT 1 NOT NULL,
    expires_at timestamp(6) without time zone NOT NULL,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: solid_queue_semaphores_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.solid_queue_semaphores_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: solid_queue_semaphores_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.solid_queue_semaphores_id_seq OWNED BY public.solid_queue_semaphores.id;


--
-- Name: source_snapshots; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.source_snapshots (
    sha256 character varying NOT NULL,
    connector character varying NOT NULL,
    connector_version character varying NOT NULL,
    operation character varying NOT NULL,
    content_type character varying NOT NULL,
    blob_key character varying NOT NULL,
    fetched_at timestamp with time zone NOT NULL,
    recorded_at timestamp with time zone NOT NULL
);


--
-- Name: submissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.submissions (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    country_code character varying NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    tax_id character varying NOT NULL,
    external_id character varying,
    policy_id character varying,
    pack_version character varying,
    repaired_at timestamp(6) without time zone,
    reference_date date,
    declared_beneficial_owners jsonb,
    applicant jsonb,
    identity_verification jsonb,
    bank_account jsonb,
    trace_context jsonb DEFAULT '{}'::jsonb NOT NULL,
    CONSTRAINT submissions_status CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('processing'::character varying)::text, ('needs_review'::character varying)::text, ('pending_rfi'::character varying)::text, ('approved'::character varying)::text, ('rejected'::character varying)::text])))
);


--
-- Name: tenants; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.tenants (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name character varying NOT NULL,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: webhook_deliveries; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.webhook_deliveries (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    outbox_event_id uuid NOT NULL,
    webhook_endpoint_id uuid NOT NULL,
    status character varying DEFAULT 'pending'::character varying NOT NULL,
    attempts integer DEFAULT 0 NOT NULL,
    next_attempt_at timestamp(6) without time zone DEFAULT now() NOT NULL,
    last_response_code integer,
    last_error character varying,
    delivered_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL,
    CONSTRAINT webhook_deliveries_status CHECK (((status)::text = ANY (ARRAY[('pending'::character varying)::text, ('delivered'::character varying)::text, ('failed'::character varying)::text])))
);


--
-- Name: webhook_endpoints; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.webhook_endpoints (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    tenant_id uuid NOT NULL,
    url character varying NOT NULL,
    signing_secret character varying NOT NULL,
    disabled_at timestamp(6) without time zone,
    created_at timestamp(6) without time zone NOT NULL,
    updated_at timestamp(6) without time zone NOT NULL
);


--
-- Name: mirror_loads id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mirror_loads ALTER COLUMN id SET DEFAULT nextval('public.mirror_loads_id_seq'::regclass);


--
-- Name: solid_queue_batch_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_batch_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_batch_executions_id_seq'::regclass);


--
-- Name: solid_queue_batches id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_batches ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_batches_id_seq'::regclass);


--
-- Name: solid_queue_blocked_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_blocked_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_blocked_executions_id_seq'::regclass);


--
-- Name: solid_queue_claimed_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_claimed_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_claimed_executions_id_seq'::regclass);


--
-- Name: solid_queue_failed_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_failed_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_failed_executions_id_seq'::regclass);


--
-- Name: solid_queue_jobs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_jobs ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_jobs_id_seq'::regclass);


--
-- Name: solid_queue_pauses id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_pauses ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_pauses_id_seq'::regclass);


--
-- Name: solid_queue_processes id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_processes ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_processes_id_seq'::regclass);


--
-- Name: solid_queue_ready_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_ready_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_ready_executions_id_seq'::regclass);


--
-- Name: solid_queue_recurring_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_recurring_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_recurring_executions_id_seq'::regclass);


--
-- Name: solid_queue_recurring_tasks id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_recurring_tasks ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_recurring_tasks_id_seq'::regclass);


--
-- Name: solid_queue_scheduled_executions id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_scheduled_executions ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_scheduled_executions_id_seq'::regclass);


--
-- Name: solid_queue_semaphores id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_semaphores ALTER COLUMN id SET DEFAULT nextval('public.solid_queue_semaphores_id_seq'::regclass);


--
-- Name: api_keys api_keys_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT api_keys_pkey PRIMARY KEY (id);


--
-- Name: ar_internal_metadata ar_internal_metadata_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.ar_internal_metadata
    ADD CONSTRAINT ar_internal_metadata_pkey PRIMARY KEY (key);


--
-- Name: check_runs check_runs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.check_runs
    ADD CONSTRAINT check_runs_pkey PRIMARY KEY (id);


--
-- Name: connector_breakers connector_breakers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_breakers
    ADD CONSTRAINT connector_breakers_pkey PRIMARY KEY (connector);


--
-- Name: connector_health connector_health_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_health
    ADD CONSTRAINT connector_health_pkey PRIMARY KEY (connector);


--
-- Name: connector_tasks connector_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_tasks
    ADD CONSTRAINT connector_tasks_pkey PRIMARY KEY (id);


--
-- Name: decisions decisions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT decisions_pkey PRIMARY KEY (id);


--
-- Name: documents documents_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT documents_pkey PRIMARY KEY (id);


--
-- Name: entities entities_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.entities
    ADD CONSTRAINT entities_pkey PRIMARY KEY (id);


--
-- Name: facts facts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.facts
    ADD CONSTRAINT facts_pkey PRIMARY KEY (id);


--
-- Name: idempotency_keys idempotency_keys_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.idempotency_keys
    ADD CONSTRAINT idempotency_keys_pkey PRIMARY KEY (id);


--
-- Name: identifiers identifiers_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identifiers
    ADD CONSTRAINT identifiers_pkey PRIMARY KEY (id);


--
-- Name: mirror_current mirror_current_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mirror_current
    ADD CONSTRAINT mirror_current_pkey PRIMARY KEY (source);


--
-- Name: mirror_loads mirror_loads_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mirror_loads
    ADD CONSTRAINT mirror_loads_pkey PRIMARY KEY (id);


--
-- Name: outbox_events outbox_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbox_events
    ADD CONSTRAINT outbox_events_pkey PRIMARY KEY (id);


--
-- Name: persons persons_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.persons
    ADD CONSTRAINT persons_pkey PRIMARY KEY (id);


--
-- Name: rate_buckets rate_buckets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rate_buckets
    ADD CONSTRAINT rate_buckets_pkey PRIMARY KEY (key);


--
-- Name: relationships relationships_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.relationships
    ADD CONSTRAINT relationships_pkey PRIMARY KEY (id);


--
-- Name: resolution_proposals resolution_proposals_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resolution_proposals
    ADD CONSTRAINT resolution_proposals_pkey PRIMARY KEY (id);


--
-- Name: reviews reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT reviews_pkey PRIMARY KEY (id);


--
-- Name: rfis rfis_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rfis
    ADD CONSTRAINT rfis_pkey PRIMARY KEY (id);


--
-- Name: schema_migrations schema_migrations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schema_migrations
    ADD CONSTRAINT schema_migrations_pkey PRIMARY KEY (version);


--
-- Name: solid_queue_batch_executions solid_queue_batch_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_batch_executions
    ADD CONSTRAINT solid_queue_batch_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_batches solid_queue_batches_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_batches
    ADD CONSTRAINT solid_queue_batches_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_blocked_executions solid_queue_blocked_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_blocked_executions
    ADD CONSTRAINT solid_queue_blocked_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_claimed_executions solid_queue_claimed_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_claimed_executions
    ADD CONSTRAINT solid_queue_claimed_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_failed_executions solid_queue_failed_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_failed_executions
    ADD CONSTRAINT solid_queue_failed_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_jobs solid_queue_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_jobs
    ADD CONSTRAINT solid_queue_jobs_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_pauses solid_queue_pauses_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_pauses
    ADD CONSTRAINT solid_queue_pauses_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_processes solid_queue_processes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_processes
    ADD CONSTRAINT solid_queue_processes_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_ready_executions solid_queue_ready_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_ready_executions
    ADD CONSTRAINT solid_queue_ready_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_recurring_executions solid_queue_recurring_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_recurring_executions
    ADD CONSTRAINT solid_queue_recurring_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_recurring_tasks solid_queue_recurring_tasks_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_recurring_tasks
    ADD CONSTRAINT solid_queue_recurring_tasks_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_scheduled_executions solid_queue_scheduled_executions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_scheduled_executions
    ADD CONSTRAINT solid_queue_scheduled_executions_pkey PRIMARY KEY (id);


--
-- Name: solid_queue_semaphores solid_queue_semaphores_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_semaphores
    ADD CONSTRAINT solid_queue_semaphores_pkey PRIMARY KEY (id);


--
-- Name: source_snapshots source_snapshots_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.source_snapshots
    ADD CONSTRAINT source_snapshots_pkey PRIMARY KEY (sha256);


--
-- Name: submissions submissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submissions
    ADD CONSTRAINT submissions_pkey PRIMARY KEY (id);


--
-- Name: tenants tenants_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.tenants
    ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);


--
-- Name: webhook_deliveries webhook_deliveries_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT webhook_deliveries_pkey PRIMARY KEY (id);


--
-- Name: webhook_endpoints webhook_endpoints_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT webhook_endpoints_pkey PRIMARY KEY (id);


--
-- Name: idx_on_submission_id_document_type_created_at_f36ac34cd6; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_on_submission_id_document_type_created_at_f36ac34cd6 ON public.documents USING btree (submission_id, document_type, created_at);


--
-- Name: index_api_keys_on_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_api_keys_on_tenant_id ON public.api_keys USING btree (tenant_id);


--
-- Name: index_api_keys_on_token_digest; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_api_keys_on_token_digest ON public.api_keys USING btree (token_digest);


--
-- Name: index_check_runs_on_next_run_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_check_runs_on_next_run_at ON public.check_runs USING btree (next_run_at) WHERE (next_run_at IS NOT NULL);


--
-- Name: index_check_runs_on_submission_id_and_check_code; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_check_runs_on_submission_id_and_check_code ON public.check_runs USING btree (submission_id, check_code);


--
-- Name: index_check_runs_on_tenant_id_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_check_runs_on_tenant_id_and_id ON public.check_runs USING btree (tenant_id, id);


--
-- Name: index_connector_tasks_on_idempotency_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_connector_tasks_on_idempotency_key ON public.connector_tasks USING btree (idempotency_key);


--
-- Name: index_connector_tasks_on_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_connector_tasks_on_tenant_id ON public.connector_tasks USING btree (tenant_id);


--
-- Name: index_connector_tasks_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_connector_tasks_pending ON public.connector_tasks USING btree (created_at) WHERE ((status)::text = 'pending'::text);


--
-- Name: index_connector_tasks_pending_deadline; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_connector_tasks_pending_deadline ON public.connector_tasks USING btree (deadline_at) WHERE ((status)::text = 'pending'::text);


--
-- Name: index_connector_tasks_reusable; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_connector_tasks_reusable ON public.connector_tasks USING btree (connector, capability, md5((identifiers)::text), completed_at) WHERE (((outcome)::text = 'ok'::text) AND ((result ->> 'cached'::text) = 'false'::text));


--
-- Name: index_connector_tasks_uncollected; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_connector_tasks_uncollected ON public.connector_tasks USING btree (completed_at) WHERE (((status)::text = 'done'::text) AND (collected_at IS NULL) AND (check_run_id IS NOT NULL));


--
-- Name: index_decisions_on_submission_id_and_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_decisions_on_submission_id_and_created_at ON public.decisions USING btree (submission_id, created_at);


--
-- Name: index_decisions_on_tenant_id_and_submission_id_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_decisions_on_tenant_id_and_submission_id_and_id ON public.decisions USING btree (tenant_id, submission_id, id);


--
-- Name: index_documents_on_tenant_id_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_documents_on_tenant_id_and_id ON public.documents USING btree (tenant_id, id);


--
-- Name: index_documents_pending; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_documents_pending ON public.documents USING btree (next_attempt_at) WHERE ((status)::text = 'pending'::text);


--
-- Name: index_entities_on_primary_identifier; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_entities_on_primary_identifier ON public.entities USING btree (primary_identifier);


--
-- Name: index_facts_on_connector_task_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_facts_on_connector_task_id ON public.facts USING btree (connector_task_id);


--
-- Name: index_facts_on_document_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_facts_on_document_id ON public.facts USING btree (document_id);


--
-- Name: index_facts_on_subject_and_field_and_observed_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_facts_on_subject_and_field_and_observed_at ON public.facts USING btree (subject, field, observed_at);


--
-- Name: index_idempotency_keys_on_tenant_id_and_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_idempotency_keys_on_tenant_id_and_key ON public.idempotency_keys USING btree (tenant_id, key);


--
-- Name: index_identifiers_on_scheme_and_value_and_scope_and_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_identifiers_on_scheme_and_value_and_scope_and_tenant_id ON public.identifiers USING btree (scheme, value, scope, tenant_id) NULLS NOT DISTINCT;


--
-- Name: index_identifiers_on_subject_type_and_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_identifiers_on_subject_type_and_subject_id ON public.identifiers USING btree (subject_type, subject_id);


--
-- Name: index_mirror_loads_on_source_and_started_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_mirror_loads_on_source_and_started_at ON public.mirror_loads USING btree (source, started_at);


--
-- Name: index_mirror_records_on_load_id_and_kind_and_key; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_mirror_records_on_load_id_and_kind_and_key ON public.mirror_records USING btree (load_id, kind, key);


--
-- Name: index_outbox_events_on_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_outbox_events_on_tenant_id ON public.outbox_events USING btree (tenant_id);


--
-- Name: index_outbox_events_on_tenant_id_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_outbox_events_on_tenant_id_and_id ON public.outbox_events USING btree (tenant_id, id);


--
-- Name: index_outbox_events_unpublished; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_outbox_events_unpublished ON public.outbox_events USING btree (created_at) WHERE (published_at IS NULL);


--
-- Name: index_persons_on_primary_identifier; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_persons_on_primary_identifier ON public.persons USING btree (primary_identifier);


--
-- Name: index_relationships_on_entity_id_and_kind; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_relationships_on_entity_id_and_kind ON public.relationships USING btree (entity_id, kind);


--
-- Name: index_relationships_on_fact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_relationships_on_fact_id ON public.relationships USING btree (fact_id);


--
-- Name: index_relationships_on_holder_type_and_holder_id_and_kind; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_relationships_on_holder_type_and_holder_id_and_kind ON public.relationships USING btree (holder_type, holder_id, kind);


--
-- Name: index_resolution_proposals_on_entity_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_resolution_proposals_on_entity_id ON public.resolution_proposals USING btree (entity_id);


--
-- Name: index_resolution_proposals_on_fact_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_resolution_proposals_on_fact_id ON public.resolution_proposals USING btree (fact_id);


--
-- Name: index_resolution_proposals_on_person_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_resolution_proposals_on_person_id ON public.resolution_proposals USING btree (person_id);


--
-- Name: index_reviews_on_submission_id_and_created_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_reviews_on_submission_id_and_created_at ON public.reviews USING btree (submission_id, created_at);


--
-- Name: index_rfis_on_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_rfis_on_expires_at ON public.rfis USING btree (expires_at) WHERE ((status)::text = 'open'::text);


--
-- Name: index_rfis_on_submission_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_rfis_on_submission_id ON public.rfis USING btree (submission_id);


--
-- Name: index_rfis_one_open_per_submission; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_rfis_one_open_per_submission ON public.rfis USING btree (submission_id) WHERE ((status)::text = 'open'::text);


--
-- Name: index_solid_queue_batch_executions_on_batch_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_batch_executions_on_batch_id ON public.solid_queue_batch_executions USING btree (batch_id);


--
-- Name: index_solid_queue_batch_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_batch_executions_on_job_id ON public.solid_queue_batch_executions USING btree (job_id);


--
-- Name: index_solid_queue_batches_on_active_job_batch_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_batches_on_active_job_batch_id ON public.solid_queue_batches USING btree (active_job_batch_id);


--
-- Name: index_solid_queue_batches_on_finished_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_batches_on_finished_at ON public.solid_queue_batches USING btree (finished_at);


--
-- Name: index_solid_queue_blocked_executions_for_maintenance; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_blocked_executions_for_maintenance ON public.solid_queue_blocked_executions USING btree (expires_at, concurrency_key);


--
-- Name: index_solid_queue_blocked_executions_for_release; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_blocked_executions_for_release ON public.solid_queue_blocked_executions USING btree (concurrency_key, priority, job_id);


--
-- Name: index_solid_queue_blocked_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_blocked_executions_on_job_id ON public.solid_queue_blocked_executions USING btree (job_id);


--
-- Name: index_solid_queue_claimed_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_claimed_executions_on_job_id ON public.solid_queue_claimed_executions USING btree (job_id);


--
-- Name: index_solid_queue_claimed_executions_on_process_id_and_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_claimed_executions_on_process_id_and_job_id ON public.solid_queue_claimed_executions USING btree (process_id, job_id);


--
-- Name: index_solid_queue_dispatch_all; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_dispatch_all ON public.solid_queue_scheduled_executions USING btree (scheduled_at, priority, job_id);


--
-- Name: index_solid_queue_failed_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_failed_executions_on_job_id ON public.solid_queue_failed_executions USING btree (job_id);


--
-- Name: index_solid_queue_jobs_for_alerting; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_jobs_for_alerting ON public.solid_queue_jobs USING btree (scheduled_at, finished_at);


--
-- Name: index_solid_queue_jobs_for_filtering; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_jobs_for_filtering ON public.solid_queue_jobs USING btree (queue_name, finished_at);


--
-- Name: index_solid_queue_jobs_on_active_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_jobs_on_active_job_id ON public.solid_queue_jobs USING btree (active_job_id);


--
-- Name: index_solid_queue_jobs_on_batch_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_jobs_on_batch_id ON public.solid_queue_jobs USING btree (batch_id);


--
-- Name: index_solid_queue_jobs_on_class_name; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_jobs_on_class_name ON public.solid_queue_jobs USING btree (class_name);


--
-- Name: index_solid_queue_jobs_on_finished_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_jobs_on_finished_at ON public.solid_queue_jobs USING btree (finished_at);


--
-- Name: index_solid_queue_pauses_on_queue_name; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_pauses_on_queue_name ON public.solid_queue_pauses USING btree (queue_name);


--
-- Name: index_solid_queue_poll_all; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_poll_all ON public.solid_queue_ready_executions USING btree (priority, job_id);


--
-- Name: index_solid_queue_poll_by_queue; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_poll_by_queue ON public.solid_queue_ready_executions USING btree (queue_name, priority, job_id);


--
-- Name: index_solid_queue_processes_on_last_heartbeat_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_processes_on_last_heartbeat_at ON public.solid_queue_processes USING btree (last_heartbeat_at);


--
-- Name: index_solid_queue_processes_on_name_and_supervisor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_processes_on_name_and_supervisor_id ON public.solid_queue_processes USING btree (name, supervisor_id);


--
-- Name: index_solid_queue_processes_on_supervisor_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_processes_on_supervisor_id ON public.solid_queue_processes USING btree (supervisor_id);


--
-- Name: index_solid_queue_ready_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_ready_executions_on_job_id ON public.solid_queue_ready_executions USING btree (job_id);


--
-- Name: index_solid_queue_recurring_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_recurring_executions_on_job_id ON public.solid_queue_recurring_executions USING btree (job_id);


--
-- Name: index_solid_queue_recurring_executions_on_task_key_and_run_at; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_recurring_executions_on_task_key_and_run_at ON public.solid_queue_recurring_executions USING btree (task_key, run_at);


--
-- Name: index_solid_queue_recurring_tasks_on_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_recurring_tasks_on_key ON public.solid_queue_recurring_tasks USING btree (key);


--
-- Name: index_solid_queue_recurring_tasks_on_static; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_recurring_tasks_on_static ON public.solid_queue_recurring_tasks USING btree (static);


--
-- Name: index_solid_queue_scheduled_executions_on_job_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_scheduled_executions_on_job_id ON public.solid_queue_scheduled_executions USING btree (job_id);


--
-- Name: index_solid_queue_semaphores_on_expires_at; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_semaphores_on_expires_at ON public.solid_queue_semaphores USING btree (expires_at);


--
-- Name: index_solid_queue_semaphores_on_key; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_solid_queue_semaphores_on_key ON public.solid_queue_semaphores USING btree (key);


--
-- Name: index_solid_queue_semaphores_on_key_and_value; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_solid_queue_semaphores_on_key_and_value ON public.solid_queue_semaphores USING btree (key, value);


--
-- Name: index_submissions_on_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_submissions_on_tenant_id ON public.submissions USING btree (tenant_id);


--
-- Name: index_submissions_on_tenant_id_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_submissions_on_tenant_id_and_id ON public.submissions USING btree (tenant_id, id);


--
-- Name: index_webhook_deliveries_due; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_webhook_deliveries_due ON public.webhook_deliveries USING btree (next_attempt_at) WHERE ((status)::text = 'pending'::text);


--
-- Name: index_webhook_deliveries_on_outbox_event_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_webhook_deliveries_on_outbox_event_id ON public.webhook_deliveries USING btree (outbox_event_id);


--
-- Name: index_webhook_deliveries_on_webhook_endpoint_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_webhook_deliveries_on_webhook_endpoint_id ON public.webhook_deliveries USING btree (webhook_endpoint_id);


--
-- Name: index_webhook_endpoints_on_tenant_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX index_webhook_endpoints_on_tenant_id ON public.webhook_endpoints USING btree (tenant_id);


--
-- Name: index_webhook_endpoints_on_tenant_id_and_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX index_webhook_endpoints_on_tenant_id_and_id ON public.webhook_endpoints USING btree (tenant_id, id);


--
-- Name: outbox_events fk_rails_00e6bcedbf; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.outbox_events
    ADD CONSTRAINT fk_rails_00e6bcedbf FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: mirror_records fk_rails_0745d4f6a3; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mirror_records
    ADD CONSTRAINT fk_rails_0745d4f6a3 FOREIGN KEY (load_id) REFERENCES public.mirror_loads(id) ON DELETE CASCADE;


--
-- Name: relationships fk_rails_0e0d2bd0e3; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.relationships
    ADD CONSTRAINT fk_rails_0e0d2bd0e3 FOREIGN KEY (entity_id) REFERENCES public.entities(id);


--
-- Name: relationships fk_rails_0e33db3c74; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.relationships
    ADD CONSTRAINT fk_rails_0e33db3c74 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: reviews fk_rails_0f6617841d; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT fk_rails_0f6617841d FOREIGN KEY (rfi_id) REFERENCES public.rfis(id);


--
-- Name: reviews fk_rails_14fb92adf0; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.reviews
    ADD CONSTRAINT fk_rails_14fb92adf0 FOREIGN KEY (tenant_id, submission_id) REFERENCES public.submissions(tenant_id, id);


--
-- Name: facts fk_rails_1d88e50804; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.facts
    ADD CONSTRAINT fk_rails_1d88e50804 FOREIGN KEY (connector_task_id) REFERENCES public.connector_tasks(id);


--
-- Name: identifiers fk_rails_262a3b55d6; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.identifiers
    ADD CONSTRAINT fk_rails_262a3b55d6 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: solid_queue_recurring_executions fk_rails_318a5533ed; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_recurring_executions
    ADD CONSTRAINT fk_rails_318a5533ed FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: api_keys fk_rails_38ba255d97; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.api_keys
    ADD CONSTRAINT fk_rails_38ba255d97 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: solid_queue_failed_executions fk_rails_39bbc7a631; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_failed_executions
    ADD CONSTRAINT fk_rails_39bbc7a631 FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: submissions fk_rails_3af3b14042; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.submissions
    ADD CONSTRAINT fk_rails_3af3b14042 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: facts fk_rails_42785c40a4; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.facts
    ADD CONSTRAINT fk_rails_42785c40a4 FOREIGN KEY (tenant_id, document_id) REFERENCES public.documents(tenant_id, id);


--
-- Name: connector_tasks fk_rails_4743ce669a; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_tasks
    ADD CONSTRAINT fk_rails_4743ce669a FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: relationships fk_rails_4b493e70d4; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.relationships
    ADD CONSTRAINT fk_rails_4b493e70d4 FOREIGN KEY (fact_id) REFERENCES public.facts(id);


--
-- Name: solid_queue_blocked_executions fk_rails_4cd34e2228; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_blocked_executions
    ADD CONSTRAINT fk_rails_4cd34e2228 FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: rfis fk_rails_552e79dfa7; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rfis
    ADD CONSTRAINT fk_rails_552e79dfa7 FOREIGN KEY (tenant_id, submission_id, decision_id) REFERENCES public.decisions(tenant_id, submission_id, id);


--
-- Name: resolution_proposals fk_rails_622f3f1757; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resolution_proposals
    ADD CONSTRAINT fk_rails_622f3f1757 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: webhook_deliveries fk_rails_743fb5097d; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT fk_rails_743fb5097d FOREIGN KEY (tenant_id, webhook_endpoint_id) REFERENCES public.webhook_endpoints(tenant_id, id);


--
-- Name: decisions fk_rails_771ef3341b; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.decisions
    ADD CONSTRAINT fk_rails_771ef3341b FOREIGN KEY (tenant_id, submission_id) REFERENCES public.submissions(tenant_id, id);


--
-- Name: facts fk_rails_7af18899f1; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.facts
    ADD CONSTRAINT fk_rails_7af18899f1 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: webhook_deliveries fk_rails_7c0bbfdb0c; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT fk_rails_7c0bbfdb0c FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: solid_queue_batch_executions fk_rails_7c5e073422; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_batch_executions
    ADD CONSTRAINT fk_rails_7c5e073422 FOREIGN KEY (batch_id) REFERENCES public.solid_queue_batches(id) ON DELETE CASCADE;


--
-- Name: resolution_proposals fk_rails_7c641ef8b3; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resolution_proposals
    ADD CONSTRAINT fk_rails_7c641ef8b3 FOREIGN KEY (fact_id) REFERENCES public.facts(id);


--
-- Name: solid_queue_ready_executions fk_rails_81fcbd66af; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_ready_executions
    ADD CONSTRAINT fk_rails_81fcbd66af FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: facts fk_rails_8bf52eccdc; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.facts
    ADD CONSTRAINT fk_rails_8bf52eccdc FOREIGN KEY (superseded_by_id) REFERENCES public.facts(id);


--
-- Name: webhook_endpoints fk_rails_8f26c71f58; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_endpoints
    ADD CONSTRAINT fk_rails_8f26c71f58 FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: facts fk_rails_955ad4399f; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.facts
    ADD CONSTRAINT fk_rails_955ad4399f FOREIGN KEY (snapshot_sha256) REFERENCES public.source_snapshots(sha256);


--
-- Name: solid_queue_claimed_executions fk_rails_9cfe4d4944; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_claimed_executions
    ADD CONSTRAINT fk_rails_9cfe4d4944 FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: webhook_deliveries fk_rails_a7bb73f6e1; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.webhook_deliveries
    ADD CONSTRAINT fk_rails_a7bb73f6e1 FOREIGN KEY (tenant_id, outbox_event_id) REFERENCES public.outbox_events(tenant_id, id);


--
-- Name: connector_tasks fk_rails_b41e7b92d4; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.connector_tasks
    ADD CONSTRAINT fk_rails_b41e7b92d4 FOREIGN KEY (tenant_id, check_run_id) REFERENCES public.check_runs(tenant_id, id);


--
-- Name: mirror_current fk_rails_b8ae3f750a; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.mirror_current
    ADD CONSTRAINT fk_rails_b8ae3f750a FOREIGN KEY (load_id) REFERENCES public.mirror_loads(id);


--
-- Name: idempotency_keys fk_rails_ba07281dde; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.idempotency_keys
    ADD CONSTRAINT fk_rails_ba07281dde FOREIGN KEY (tenant_id) REFERENCES public.tenants(id);


--
-- Name: solid_queue_batch_executions fk_rails_bc9f981155; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_batch_executions
    ADD CONSTRAINT fk_rails_bc9f981155 FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: resolution_proposals fk_rails_be0f7b5ff6; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resolution_proposals
    ADD CONSTRAINT fk_rails_be0f7b5ff6 FOREIGN KEY (person_id) REFERENCES public.persons(id);


--
-- Name: rfis fk_rails_c229d62b65; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rfis
    ADD CONSTRAINT fk_rails_c229d62b65 FOREIGN KEY (tenant_id, submission_id) REFERENCES public.submissions(tenant_id, id);


--
-- Name: solid_queue_scheduled_executions fk_rails_c4316f352d; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.solid_queue_scheduled_executions
    ADD CONSTRAINT fk_rails_c4316f352d FOREIGN KEY (job_id) REFERENCES public.solid_queue_jobs(id) ON DELETE CASCADE;


--
-- Name: resolution_proposals fk_rails_d21235dc0b; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.resolution_proposals
    ADD CONSTRAINT fk_rails_d21235dc0b FOREIGN KEY (entity_id) REFERENCES public.entities(id);


--
-- Name: check_runs fk_rails_ea8cff2bcb; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.check_runs
    ADD CONSTRAINT fk_rails_ea8cff2bcb FOREIGN KEY (tenant_id, submission_id) REFERENCES public.submissions(tenant_id, id);


--
-- Name: documents fk_rails_f0f908876e; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.documents
    ADD CONSTRAINT fk_rails_f0f908876e FOREIGN KEY (tenant_id, submission_id) REFERENCES public.submissions(tenant_id, id);


--
-- Name: connector_tasks api_inserts_pending_only; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY api_inserts_pending_only ON public.connector_tasks AS RESTRICTIVE FOR INSERT TO legajo_api WITH CHECK ((((status)::text = 'pending'::text) AND (attempts = 0) AND (outcome IS NULL) AND (result IS NULL) AND (connector IS NULL) AND (claimed_at IS NULL) AND (completed_at IS NULL) AND (collected_at IS NULL)));


--
-- Name: documents api_inserts_pending_only; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY api_inserts_pending_only ON public.documents AS RESTRICTIVE FOR INSERT TO legajo_api WITH CHECK ((((status)::text = 'pending'::text) AND (attempts = 0) AND (next_attempt_at IS NULL) AND (validation IS NULL) AND (extraction IS NULL) AND (settled_at IS NULL)));


--
-- Name: check_runs; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.check_runs ENABLE ROW LEVEL SECURITY;

--
-- Name: connector_tasks; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.connector_tasks ENABLE ROW LEVEL SECURITY;

--
-- Name: decisions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.decisions ENABLE ROW LEVEL SECURITY;

--
-- Name: documents; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;

--
-- Name: facts; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.facts ENABLE ROW LEVEL SECURITY;

--
-- Name: idempotency_keys; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.idempotency_keys ENABLE ROW LEVEL SECURITY;

--
-- Name: identifiers; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.identifiers ENABLE ROW LEVEL SECURITY;

--
-- Name: outbox_events; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.outbox_events ENABLE ROW LEVEL SECURITY;

--
-- Name: facts public_or_own_tenant; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY public_or_own_tenant ON public.facts FOR SELECT TO legajo_api USING ((((scope)::text = 'public'::text) OR ((tenant_id)::text = current_setting('app.tenant_id'::text, true))));


--
-- Name: identifiers public_or_own_tenant; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY public_or_own_tenant ON public.identifiers FOR SELECT TO legajo_api USING ((((scope)::text = 'public'::text) OR ((tenant_id)::text = current_setting('app.tenant_id'::text, true))));


--
-- Name: relationships public_or_own_tenant; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY public_or_own_tenant ON public.relationships FOR SELECT TO legajo_api USING ((((scope)::text = 'public'::text) OR ((tenant_id)::text = current_setting('app.tenant_id'::text, true))));


--
-- Name: resolution_proposals public_or_own_tenant; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY public_or_own_tenant ON public.resolution_proposals FOR SELECT TO legajo_api USING ((((scope)::text = 'public'::text) OR ((tenant_id)::text = current_setting('app.tenant_id'::text, true))));


--
-- Name: relationships; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.relationships ENABLE ROW LEVEL SECURITY;

--
-- Name: resolution_proposals; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.resolution_proposals ENABLE ROW LEVEL SECURITY;

--
-- Name: reviews; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.reviews ENABLE ROW LEVEL SECURITY;

--
-- Name: rfis; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.rfis ENABLE ROW LEVEL SECURITY;

--
-- Name: submissions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.submissions ENABLE ROW LEVEL SECURITY;

--
-- Name: check_runs tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.check_runs TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: connector_tasks tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.connector_tasks TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: decisions tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.decisions TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: documents tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.documents TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: idempotency_keys tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.idempotency_keys TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: outbox_events tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.outbox_events TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: reviews tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.reviews TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: rfis tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.rfis TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: submissions tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.submissions TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: webhook_deliveries tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.webhook_deliveries TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: webhook_endpoints tenant_isolation; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY tenant_isolation ON public.webhook_endpoints TO legajo_api USING (((tenant_id)::text = current_setting('app.tenant_id'::text, true))) WITH CHECK (((tenant_id)::text = current_setting('app.tenant_id'::text, true)));


--
-- Name: webhook_deliveries; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.webhook_deliveries ENABLE ROW LEVEL SECURITY;

--
-- Name: webhook_endpoints; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.webhook_endpoints ENABLE ROW LEVEL SECURITY;

--
-- PostgreSQL database dump complete
--

SET search_path TO "$user", public;

INSERT INTO "schema_migrations" (version) VALUES
('20261214000019'),
('20261214000018'),
('20261214000017'),
('20261214000016'),
('20261214000015'),
('20261214000014'),
('20261214000013'),
('20261214000012'),
('20261214000011'),
('20261214000010'),
('20261214000009'),
('20261214000008'),
('20261214000007'),
('20261214000006'),
('20261214000005'),
('20261214000004'),
('20261214000003'),
('20261214000002'),
('20261214000001'),
('20261214000000');


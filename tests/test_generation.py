from copy import deepcopy
import json

import httpx
import openai
import pytest

from src.common.io import load_json, read_jsonl
from src.experiments.contracts import ContractError
from src.experiments.generation_config import load_generation_config, validate_generation_pair
from src.experiments.generation_runner import build_generation_request, main, run_generation
from src.rag.generation_contracts import validate_generation_payload
from src.rag.generator import Generator
from src.rag.llm_client import LLMError, MockClient, OpenAIClient, load_api_key


@pytest.fixture
def config():
    return load_generation_config("configs/experiments/exp_generation_k01_v1.yaml")


@pytest.fixture
def prompt():
    return read_jsonl("configs/generation_mock_prompts.jsonl")[0]


@pytest.fixture
def generation_request(config, prompt):
    return build_generation_request(
        config,
        prompt,
        "mock_generation_k01_v1",
        allow_empty_contexts=True,
    )


@pytest.fixture
def context_payloads(generation_request):
    context = {
        "rank": 1,
        "chunk_id": "final-chunk-1",
        "document_id": "final-document-1",
        "title": "Final title",
        "url": None,
        "text": "The final post-truncation Context body.",
    }
    request = deepcopy(generation_request)
    request["contexts"] = [context]
    request["messages"] = [
        {"role": "user", "content": f"Use this Context exactly:\n{context['text']}"}
    ]
    prompt = {
        key: deepcopy(request[key])
        for key in ("query_id", "messages", "prompt_version", "retrieval_run_id", "contexts")
    }
    result = Generator(MockClient()).generate(request)
    return {"prompt": prompt, "request": request, "result": result}


def response_body(**changes):
    body = {
        "id": "resp_offline", "object": "response", "created_at": 0,
        "model": "test-model-snapshot", "status": "completed",
        "output": [{"type": "message", "id": "msg_offline", "role": "assistant", "status": "completed",
                    "content": [{"type": "output_text", "text": "Offline SDK answer", "annotations": []}]}],
        "usage": {"input_tokens": 20, "output_tokens": 7, "total_tokens": 27,
                  "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
    }
    body.update(changes)
    return body


def sdk_client(handler):
    return openai.OpenAI(api_key="offline-test-placeholder", http_client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_mock_without_model_or_key(generation_request, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = Generator(MockClient()).generate(generation_request)
    assert result["status"] == "success" and result["is_mock"]
    assert result["model"] is None
    assert result["input_tokens"] is None and result["output_tokens"] is None
    assert result["generation_latency_ms"] >= 0
    assert result["query_id"] == generation_request["query_id"]


@pytest.mark.parametrize("key", ["query_id", "run_id", "messages", "generation_config", "model", "prompt_version"])
def test_missing_contract_field_rejected(generation_request, key):
    generation_request.pop(key)
    with pytest.raises(ContractError):
        Generator(MockClient()).generate(generation_request)


@pytest.mark.parametrize("value", [[], [{"role": "user", "content": " "}], [{"role": "tool", "content": "x"}]])
def test_invalid_messages(generation_request, value):
    generation_request["messages"] = value
    with pytest.raises(ContractError):
        Generator(MockClient()).generate(generation_request)


@pytest.mark.parametrize("kind", ["prompt", "request", "result"])
def test_context_text_is_required(context_payloads, kind):
    payload = deepcopy(context_payloads[kind])
    payload["contexts"][0].pop("text")
    with pytest.raises(ContractError):
        validate_generation_payload(kind, payload)


@pytest.mark.parametrize("kind", ["context_input", "prompt", "request", "result"])
@pytest.mark.parametrize("invalid_text", [None, "", " \t\n"])
def test_context_text_rejects_null_empty_and_whitespace(
    context_payloads, kind, invalid_text
):
    if kind == "context_input":
        payload = {
            "query_id": "q-context",
            "query": "A valid question?",
            "retrieval_run_id": "retrieval-v1",
            "contexts": [deepcopy(context_payloads["prompt"]["contexts"][0])],
        }
    else:
        payload = deepcopy(context_payloads[kind])
    payload["contexts"][0]["text"] = invalid_text
    with pytest.raises(ContractError):
        validate_generation_payload(kind, payload)


@pytest.mark.parametrize("kind", ["prompt", "request", "result"])
def test_context_text_valid_payload_passes(context_payloads, kind):
    validate_generation_payload(kind, context_payloads[kind])


@pytest.mark.parametrize("kind", ["prompt", "request"])
def test_context_text_must_be_present_verbatim_in_messages(context_payloads, kind):
    payload = deepcopy(context_payloads[kind])
    payload["messages"][0]["content"] = "A different Context body was sent."
    with pytest.raises(ContractError, match="context/message binding"):
        validate_generation_payload(kind, payload)


def test_empty_contexts_require_explicit_mock_smoke_mode(config, prompt):
    with pytest.raises(ContractError, match="standalone Mock smoke"):
        build_generation_request(config, prompt, "mock_generation_k01_v1")
    request = build_generation_request(
        config,
        prompt,
        "mock_generation_k01_v1",
        allow_empty_contexts=True,
    )
    assert request["contexts"] == []


@pytest.mark.parametrize("key", ["reference_answer", "ground_truth_document_ids", "qrels", "required_facts", "api_key"])
def test_evaluation_and_secret_fields_not_accepted(generation_request, key):
    generation_request[key] = "sensitive-data"
    with pytest.raises(ContractError) as error:
        Generator(MockClient()).generate(generation_request)
    assert "sensitive-data" not in str(error.value)


def test_sdk_request_usage_and_options(generation_request):
    captured = []
    def handler(http_request):
        captured.append(json.loads(http_request.content))
        return httpx.Response(200, json=response_body())
    generation_request["model"] = "team-selected-model"
    with sdk_client(handler) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == "success" and not result["is_mock"]
    assert result["model"] == "test-model-snapshot" and result["requested_model"] == generation_request["model"]
    assert (result["input_tokens"], result["output_tokens"]) == (20, 7)
    assert captured == [{"model": "team-selected-model", "input": generation_request["messages"], "store": False}]


def test_supported_options_mapping(generation_request):
    captured = []
    def handler(http_request):
        captured.append(json.loads(http_request.content))
        return httpx.Response(200, json=response_body())
    generation_request["model"] = "team-selected-model"
    options = {"max_output_tokens": 128, "reasoning_effort": "low", "text_verbosity": "low"}
    generation_request["generation_config"].update(options=options, supported_options=list(options))
    with sdk_client(handler) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == "success"
    assert captured[0]["reasoning"] == {"effort": "low"}
    assert captured[0]["text"] == {"verbosity": "low"}
    assert captured[0]["max_output_tokens"] == 128


def test_unapproved_option_fails_without_call(generation_request):
    generation_request["model"] = "team-selected-model"
    generation_request["generation_config"]["options"] = {"temperature": 0.2}
    def handler(_):
        pytest.fail("Unsupported option must never be transmitted")
    with sdk_client(handler) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["error"]["code"] == "unsupported_option"


@pytest.mark.parametrize("http_status,code,retryable,expected_calls", [
    (401, "authentication_error", False, 1), (403, "permission_error", False, 1),
    (400, "request_error", False, 1), (429, "rate_limit", True, 3),
    (500, "service_error", True, 3),
])
def test_sdk_errors_and_retry_limits(generation_request, http_status, code, retryable, expected_calls):
    calls = []
    def handler(_):
        calls.append(1)
        return httpx.Response(http_status, headers={"retry-after-ms": "1"},
                              json={"error": {"message": "secret-must-not-be-logged", "type": "test_error"}})
    generation_request["model"] = "team-selected-model"
    with sdk_client(handler) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert len(calls) == expected_calls
    assert result["status"] == "error"
    assert result["error"]["code"] == code and result["error"]["retryable"] == retryable
    assert result["input_tokens"] is None
    assert "secret-must-not-be-logged" not in json.dumps(result)


def test_timeout_and_eventual_retry_success(generation_request):
    calls = []
    generation_request["model"] = "team-selected-model"
    generation_request["generation_config"]["max_retries"] = 1
    def handler(http_request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ReadTimeout("private-header", request=http_request)
        return httpx.Response(200, json=response_body())
    with sdk_client(handler) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == "success" and len(calls) == 2


def test_timeout_exhaustion(generation_request):
    calls = []
    generation_request["model"] = "team-selected-model"
    generation_request["generation_config"]["max_retries"] = 0
    def handler(http_request):
        calls.append(1)
        raise httpx.ReadTimeout("private-header", request=http_request)
    with sdk_client(handler) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert len(calls) == 1
    assert result["error"]["code"] == "timeout"
    assert result["generation_latency_ms"] >= 0


@pytest.mark.parametrize("body,status,error_code", [
    (response_body(output=[]), "error", "empty_response"),
    (response_body(status="incomplete"), "error", "incomplete_response"),
    (response_body(output=[{"type": "message", "id": "msg_offline", "role": "assistant", "status": "completed",
                            "content": [{"type": "refusal", "refusal": "Cannot answer"}]}]), "abstained", None),
])
def test_empty_incomplete_and_refused_response(generation_request, body, status, error_code):
    generation_request["model"] = "team-selected-model"
    with sdk_client(lambda _: httpx.Response(200, json=body)) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == status and result["answer"] is None
    assert (result["error"]["code"] if result["error"] else None) == error_code
    assert result["input_tokens"] == 20


def test_unknown_usage_is_null(generation_request):
    generation_request["model"] = "team-selected-model"
    with sdk_client(lambda _: httpx.Response(200, json=response_body(usage=None))) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == "success" and result["input_tokens"] is None


def test_missing_model_and_key(generation_request, monkeypatch, tmp_path):
    result = Generator(OpenAIClient()).generate(generation_request)
    assert "generation.model" in result["error"]["message"]
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(LLMError, match="OPENAI_API_KEY"):
        load_api_key(tmp_path / "missing.env")
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=offline-env-placeholder\n", encoding="utf-8")
    assert load_api_key(env_file) == "offline-env-placeholder"
    monkeypatch.setenv("OPENAI_API_KEY", "environment-wins")
    assert load_api_key(env_file) == "environment-wins"


def test_k01_k02_controls_and_context_counts(config, prompt):
    k02 = load_generation_config("configs/experiments/exp_generation_k02_v1.yaml")
    validate_generation_pair(config, k02)
    contexts = [
        {
            "rank": i,
            "chunk_id": f"c{i}",
            "document_id": "d1",
            "title": "title",
            "url": None,
            "text": f"Final Context body {i}",
        }
        for i in range(1, 6)
    ]
    prompt["messages"] = [
        {"role": "user", "content": "\n".join(context["text"] for context in contexts)}
    ]
    prompt["contexts"] = contexts
    assert len(build_generation_request(k02, prompt, "test_v1")["contexts"]) == 5
    with pytest.raises(ContractError):
        build_generation_request(config, prompt, "test_v1")
    prompt["contexts"] = contexts[:3]
    assert len(build_generation_request(config, prompt, "test_v1")["contexts"]) == 3
    k02["generation"]["model"] = "different-model"
    with pytest.raises(ValueError):
        validate_generation_pair(config, k02)


def test_final_truncated_contexts_reach_client_and_result_unchanged(config, prompt):
    original_bodies = [
        f"Context {rank} body that ends with text removed by truncation"
        for rank in range(1, 4)
    ]
    contexts = [
        {
            "rank": rank,
            "chunk_id": f"truncated-{rank}",
            "document_id": f"document-{rank}",
            "title": "title",
            "url": None,
            "text": body.removesuffix(" removed by truncation"),
        }
        for rank, body in enumerate(original_bodies, 1)
    ]
    prompt["contexts"] = contexts
    prompt["messages"] = [
        {
            "role": "user",
            "content": "FINAL_CONTEXTS\n" + "\n---\n".join(c["text"] for c in contexts),
        }
    ]
    request = build_generation_request(config, prompt, "truncation_v1")

    class CapturingClient(MockClient):
        def generate(self, messages, model, generation_config):
            self.captured_messages = deepcopy(messages)
            return super().generate(messages, model, generation_config)

    client = CapturingClient()
    result = Generator(client).generate(request)
    delivered = "\n".join(message["content"] for message in client.captured_messages)
    assert all(context["text"] in delivered for context in contexts)
    assert all(original not in delivered for original in original_bodies)
    assert result["contexts"] == request["contexts"] == contexts


def test_artifacts_and_no_overwrite(config, prompt, tmp_path):
    output = run_generation(config, [prompt], output_root=tmp_path, run_id="mock_test_v1")
    out = tmp_path / "mock_test_v1"
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    with pytest.raises(FileExistsError):
        run_generation(config, [prompt], output_root=tmp_path, run_id="mock_test_v1")
    assert before == {p.name: p.read_bytes() for p in out.iterdir()}
    assert output["summary"]["quality_score"] is None
    assert output["summary"]["evaluation_status"] == "not_evaluated"
    assert output["summary"]["coverage"] == "partial"
    assert load_json(out / "generation_manifest.json")["status"] == "completed"
    assert read_jsonl(out / "generation_errors.jsonl") == []
    validate_generation_payload("result", read_jsonl(out / "generation_results.jsonl")[0])


def test_error_artifacts_and_summary(config, prompt, tmp_path):
    result = run_generation(config, [prompt], output_root=tmp_path,
                            client=MockClient(error=LLMError("timeout", "Timeout", True)))
    out = tmp_path / config["experiment_id"]
    assert result["summary"]["error_count"] == 1
    assert result["summary"]["quality_score"] is None
    assert len(read_jsonl(out / "generation_errors.jsonl")) == 1
    assert load_json(out / "generation_manifest.json")["status"] == "completed_with_errors"


@pytest.mark.parametrize("run_id", ["../escape", "/outside", "a/b"])
def test_run_path_traversal_rejected(config, prompt, tmp_path, run_id):
    with pytest.raises(ContractError):
        run_generation(config, [prompt], output_root=tmp_path, run_id=run_id)


def test_preflight_before_output_or_call(config, prompt, tmp_path):
    with pytest.raises(ContractError, match="model"):
        run_generation(config, [prompt], output_root=tmp_path, live=True)
    with pytest.raises(ContractError, match="Duplicate"):
        run_generation(config, [prompt, prompt], output_root=tmp_path)
    assert not list(tmp_path.iterdir())


def test_cli_offline(config, tmp_path, capsys):
    assert main(["--config", "configs/experiments/exp_generation_k01_v1.yaml",
                 "--prompts", "configs/generation_mock_prompts.jsonl", "--mock",
                 "--output-root", str(tmp_path), "--run-id", "mock_cli_v1"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["is_mock"]


def test_secrets_and_invalid_options_rejected_in_config(config):
    config["generation"]["api_key"] = "private-placeholder"
    with pytest.raises(ContractError) as error:
        validate_generation_payload("config", config)
    assert "private-placeholder" not in str(error.value)


def test_incomplete_refusal_is_error(generation_request):
    """An unfinished response must not count as a completed abstention."""
    generation_request["model"] = "team-selected-model"
    body = response_body(status="incomplete", output=[{
        "type": "message", "id": "msg_offline", "role": "assistant", "status": "incomplete",
        "content": [{"type": "refusal", "refusal": "Partial refusal"}],
    }])
    with sdk_client(lambda _: httpx.Response(200, json=body)) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == "error"
    assert result["error"]["code"] == "incomplete_response"


def test_full_generation_coverage_is_distinct_from_evaluation(config, prompt, tmp_path):
    config["evaluation"]["expected_question_count"] = 1
    result = run_generation(config, [prompt], output_root=tmp_path)
    assert result["summary"]["coverage"] == "full"
    assert result["summary"]["evaluation_status"] == "not_evaluated"
    assert result["summary"]["quality_score"] is None


def test_generation_count_cannot_exceed_expected(config, prompt, tmp_path):
    from copy import deepcopy

    config["evaluation"]["expected_question_count"] = 1
    other_prompt = deepcopy(prompt)
    other_prompt["query_id"] = "other_query"
    with pytest.raises(ContractError, match="expected_question_count"):
        run_generation(config, [prompt, other_prompt], output_root=tmp_path)
    assert not list(tmp_path.iterdir())


def test_comparison_experiments_require_distinct_ids(config):
    k02 = load_generation_config("configs/experiments/exp_generation_k02_v1.yaml")
    k02["experiment_id"] = config["experiment_id"]
    with pytest.raises(ValueError, match="distinct experiment_id"):
        validate_generation_pair(config, k02)


def test_documented_contract_examples_match_generator():
    """The published input/output examples must remain usable by collaborators."""
    from pathlib import Path
    import re

    document = Path("docs/generation_contract.md").read_text(encoding="utf-8")
    examples = [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", document, re.S)]
    for kind, example in zip(("context_input", "request", "result"), examples[:3]):
        validate_generation_payload(kind, example)
    generated = Generator(MockClient()).generate(examples[1])
    generated.pop("generation_latency_ms")
    expected = {key: value for key, value in examples[2].items() if key != "generation_latency_ms"}
    assert generated == expected


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), -float("inf")])
def test_contract_rejects_nonfinite_numbers(generation_request, invalid):
    generation_request["generation_config"]["options"] = {"temperature": invalid}
    generation_request["generation_config"]["supported_options"] = ["temperature"]
    with pytest.raises(ContractError):
        validate_generation_payload("request", generation_request)


def test_invalid_yaml_cli_has_safe_error(tmp_path, capsys):
    config_file = tmp_path / "invalid.yaml"
    config_file.write_text('generation: ["private-test-value"\n', encoding="utf-8")
    with pytest.raises(SystemExit) as error:
        main(["--config", str(config_file), "--prompts", "configs/generation_mock_prompts.jsonl"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "YAML" in message and "private-test-value" not in message


def test_completed_results_survive_later_client_failure(config, prompt, tmp_path, monkeypatch):
    from copy import deepcopy
    from src.rag.llm_client import LLMResponse

    other = deepcopy(prompt)
    other["query_id"] = "other_query"
    original_generate = Generator.generate
    def fail_second(generator, request):
        if request["query_id"] == "other_query":
            raise ContractError("Forced pipeline interruption")
        return original_generate(generator, request)
    monkeypatch.setattr(Generator, "generate", fail_second)
    with pytest.raises(ContractError):
        run_generation(config, [prompt, other], output_root=tmp_path,
                       client=MockClient(response=LLMResponse(answer="Already completed answer")))
    out = tmp_path / config["experiment_id"]
    assert read_jsonl(out / "generation_results.jsonl")[0]["answer"] == "Already completed answer"
    manifest = load_json(out / "generation_manifest.json")
    assert manifest["status"] == "failed"
    assert manifest["counts"]["success_count"] == 1
    assert manifest["processed_query_ids"] == [prompt["query_id"]]
    assert manifest["pending_query_ids"] == [other["query_id"]]
    assert manifest["active_query_id"] == other["query_id"]


@pytest.mark.parametrize("abstained", [False, True])
def test_full_coverage_does_not_hide_errors_or_abstentions(config, prompt, tmp_path, abstained):
    from src.rag.llm_client import LLMResponse

    config["evaluation"]["expected_question_count"] = 1
    client = MockClient(response=LLMResponse(refused=True)) if abstained else MockClient(error=LLMError("timeout", "Timeout", True))
    result = run_generation(config, [prompt], output_root=tmp_path, client=client)
    summary = result["summary"]
    assert summary["coverage"] == "full"
    assert summary["success_count"] == 0
    assert summary["abstained_count" if abstained else "error_count"] == 1
    assert summary["quality_score"] is None


def make_prompts(prompt, count):
    from copy import deepcopy
    rows = [deepcopy(prompt) for _ in range(count)]
    for index, row in enumerate(rows):
        row["query_id"] = f"query_{index}"
    return rows


def test_cli_limit_records_excluded_queries(config, prompt, tmp_path, capsys):
    rows = make_prompts(prompt, 3)
    source = tmp_path / "prompts.jsonl"
    source.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    assert main(["--config", "configs/experiments/exp_generation_k01_v1.yaml",
                 "--prompts", str(source), "--output-root", str(tmp_path), "--run-id", "selection_v1"]) == 0
    captured = capsys.readouterr()
    assert "1/3" in captured.err and "2 excluded" in captured.err
    summary = json.loads(captured.out)["summary"]
    assert summary["input_query_count"] == 3 and summary["excluded_query_count"] == 2
    manifest = load_json(tmp_path / "selection_v1/generation_manifest.json")
    assert manifest["selected_query_ids"] == ["query_0"]
    assert manifest["excluded_query_ids"] == ["query_1", "query_2"]
    assert manifest["processed_query_ids"] == ["query_0"]
    assert manifest["pending_query_ids"] == []


def test_excluded_inputs_are_validated(config, prompt, tmp_path):
    rows = make_prompts(prompt, 2)
    rows[1]["messages"] = []
    with pytest.raises(ContractError):
        run_generation(config, rows, limit=1, output_root=tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("field,value", [("input_tokens", -1), ("output_tokens", float("nan")), ("model", {"bad": "type"})])
def test_malformed_response_is_recorded_and_later_queries_continue(config, prompt, tmp_path, field, value):
    from src.rag.llm_client import LLMResponse
    class SequenceClient:
        provider, is_mock = "openai", True
        calls = 0
        def generate(self, messages, model, generation_config):
            self.calls += 1
            response = LLMResponse(answer="Response to preserve", input_tokens=12, output_tokens=3)
            if self.calls == 2:
                setattr(response, field, value)
            return response
    result = run_generation(config, make_prompts(prompt, 3), output_root=tmp_path, client=SequenceClient())
    rows = read_jsonl(tmp_path / config["experiment_id"] / "generation_results.jsonl")
    assert [r["status"] for r in rows] == ["success", "error", "success"]
    assert rows[1]["error"]["code"] == "invalid_response"
    assert rows[1]["partial_answer"] == "Response to preserve"
    assert rows[1]["answer"] is None
    assert result["summary"]["query_count"] == 3
    assert len(read_jsonl(tmp_path / config["experiment_id"] / "generation_errors.jsonl")) == 1


def test_known_tokens_are_preserved_when_other_usage_is_missing(config, prompt, tmp_path):
    from src.rag.llm_client import LLMResponse
    class SequenceClient:
        provider, is_mock = "openai", True
        calls = 0
        def generate(self, messages, model, generation_config):
            self.calls += 1
            if self.calls == 2:
                raise LLMError("timeout", "Timeout", True)
            return LLMResponse(answer="Answer", input_tokens=10, output_tokens=4)
    result = run_generation(config, make_prompts(prompt, 3), output_root=tmp_path, client=SequenceClient())
    summary = result["summary"]
    assert summary["input_tokens"] is None and summary["output_tokens"] is None
    assert (summary["known_input_tokens"], summary["known_output_tokens"]) == (20, 8)
    assert summary["input_tokens_measured_query_count"] == 2
    assert summary["input_tokens_unmeasured_query_count"] == 1


@pytest.mark.parametrize("invalid_usage", [False, True])
def test_partial_answer_is_retained_as_diagnostic(generation_request, invalid_usage):
    generation_request["model"] = "team-selected-model"
    body = response_body(status="incomplete")
    if invalid_usage:
        body["usage"]["input_tokens"] = -1
    with sdk_client(lambda _: httpx.Response(200, json=body)) as sdk:
        result = Generator(OpenAIClient(sdk_client=sdk)).generate(generation_request)
    assert result["status"] == "error" and result["answer"] is None
    assert result["partial_answer"] == "Offline SDK answer"
    assert result["error"]["code"] == ("invalid_response" if invalid_usage else "incomplete_response")


def test_interrupt_preserves_completed_and_pending_queries(config, prompt, tmp_path, monkeypatch):
    original_generate = Generator.generate
    def interrupt_second(generator, request):
        if request["query_id"] == "query_1":
            raise KeyboardInterrupt
        return original_generate(generator, request)
    monkeypatch.setattr(Generator, "generate", interrupt_second)
    with pytest.raises(KeyboardInterrupt):
        run_generation(config, make_prompts(prompt, 3), output_root=tmp_path)
    out = tmp_path / config["experiment_id"]
    assert len(read_jsonl(out / "generation_results.jsonl")) == 1
    manifest = load_json(out / "generation_manifest.json")
    assert manifest["status"] == "interrupted"
    assert manifest["pending_query_ids"] == ["query_1", "query_2"]


def test_atomic_manifest_write_preserves_previous_snapshot(tmp_path, monkeypatch):
    from pathlib import Path
    from src.experiments.generation_runner import _write_state
    path = tmp_path / "manifest.json"
    _write_state(path, {"status": "running"})
    original_replace = Path.replace
    def fail_replace(self, target):
        if target == path:
            raise OSError("Injected storage failure")
        return original_replace(self, target)
    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError):
        _write_state(path, {"status": "completed"})
    assert load_json(path) == {"status": "running"}
    assert list(tmp_path.iterdir()) == [path]


def test_summary_failure_retains_all_generated_results(config, prompt, tmp_path, monkeypatch):
    import src.experiments.generation_runner as runner
    original_write = runner._write_state
    def fail_summary(path, payload):
        if path.name == "generation_summary.json":
            raise OSError("Injected storage failure")
        return original_write(path, payload)
    monkeypatch.setattr(runner, "_write_state", fail_summary)
    with pytest.raises(OSError):
        run_generation(config, make_prompts(prompt, 3), output_root=tmp_path)
    out = tmp_path / config["experiment_id"]
    assert len(read_jsonl(out / "generation_results.jsonl")) == 3
    manifest = load_json(out / "generation_manifest.json")
    assert manifest["status"] == "failed" and manifest["failure_stage"] == "saving_summary"
    assert manifest["processed_query_count"] == 3 and manifest["pending_query_ids"] == []


@pytest.mark.parametrize("source", [
    "experiment_id: private-first\nexperiment_id: private-second\n",
    "generation:\n  model: private-first\n  model: private-second\n",
])
def test_duplicate_yaml_keys_are_not_silently_overwritten(tmp_path, source):
    path = tmp_path / "duplicate.yaml"
    path.write_text(source, encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid Generation YAML") as error:
        load_generation_config(path)
    assert "private-first" not in str(error.value) and "private-second" not in str(error.value)


@pytest.mark.parametrize("field", ["query_id", "role"])
def test_duplicate_prompt_json_keys_are_not_silently_overwritten(prompt, tmp_path, field):
    from src.experiments.generation_runner import load_generation_prompts
    source = json.dumps(prompt).replace(f'"{field}":', f'"{field}": "private-first", "{field}":', 1)
    path = tmp_path / "duplicate.jsonl"
    path.write_text(source, encoding="utf-8")
    with pytest.raises(ContractError, match="line 1") as error:
        load_generation_prompts(path)
    assert "private-first" not in str(error.value)


def test_duplicate_excluded_query_is_rejected_before_calls(config, prompt, tmp_path):
    rows = make_prompts(prompt, 3)
    rows[2]["query_id"] = rows[0]["query_id"]
    with pytest.raises(ContractError, match="Duplicate query_id"):
        run_generation(config, rows, limit=1, output_root=tmp_path)
    assert not list(tmp_path.iterdir())


def test_final_manifest_failure_never_marks_run_completed(config, prompt, tmp_path, monkeypatch):
    import src.experiments.generation_runner as runner
    original_write = runner._write_state
    def fail_final(path, payload):
        if path.name == "generation_manifest.json" and payload["status"] == "completed":
            raise OSError("Injected finalization failure")
        return original_write(path, payload)
    monkeypatch.setattr(runner, "_write_state", fail_final)
    with pytest.raises(OSError):
        run_generation(config, make_prompts(prompt, 3), output_root=tmp_path)
    out = tmp_path / config["experiment_id"]
    manifest = load_json(out / "generation_manifest.json")
    assert manifest["status"] == "failed" and manifest["failure_stage"] == "finalizing_manifest"
    assert len(read_jsonl(out / "generation_results.jsonl")) == 3
    assert manifest["processed_query_ids"] == ["query_0", "query_1", "query_2"]


def test_secondary_manifest_failure_does_not_mask_primary_error(config, prompt, tmp_path, monkeypatch, caplog):
    import src.experiments.generation_runner as runner
    original_write = runner._write_state
    def fail_progress(path, payload):
        if path.name == "generation_manifest.json" and payload["processed_query_count"]:
            raise OSError("secondary failure" if payload["status"] == "failed" else "primary failure")
        return original_write(path, payload)
    monkeypatch.setattr(runner, "_write_state", fail_progress)
    with pytest.raises(OSError, match="primary failure"):
        run_generation(config, make_prompts(prompt, 3), output_root=tmp_path)
    out = tmp_path / config["experiment_id"]
    assert len(read_jsonl(out / "generation_results.jsonl")) == 1
    assert load_json(out / "generation_manifest.json")["status"] == "running"
    assert "Unable to update" in caplog.text
    assert "secondary failure" not in caplog.text


def test_artifact_open_failure_prevents_client_calls(config, prompt, tmp_path, monkeypatch):
    from pathlib import Path
    original_open = Path.open
    def fail_error_file(self, *args, **kwargs):
        if self.name == "generation_errors.jsonl":
            raise OSError("Injected file open failure")
        return original_open(self, *args, **kwargs)
    monkeypatch.setattr(Path, "open", fail_error_file)
    class NoCallsClient(MockClient):
        def generate(self, *args, **kwargs):
            pytest.fail("No request should precede artifact opening")
    with pytest.raises(OSError):
        run_generation(config, [prompt], output_root=tmp_path, client=NoCallsClient())
    manifest = load_json(tmp_path / config["experiment_id"] / "generation_manifest.json")
    assert manifest["status"] == "failed" and manifest["processed_query_count"] == 0
    assert manifest["pending_query_ids"] == [prompt["query_id"]]


def test_mixed_results_conserve_every_selected_and_excluded_query(config, prompt, tmp_path):
    from src.rag.llm_client import LLMResponse
    class SequenceClient:
        provider, is_mock = "openai", True
        calls = 0
        def generate(self, messages, model, generation_config):
            self.calls += 1
            if self.calls == 2:
                raise LLMError("timeout", "Timeout", True)
            return LLMResponse(answer="Answer", refused=self.calls == 3, input_tokens=10, output_tokens=2)
    result = run_generation(config, make_prompts(prompt, 5), limit=3, output_root=tmp_path, client=SequenceClient())
    out = tmp_path / config["experiment_id"]
    rows = read_jsonl(out / "generation_results.jsonl")
    errors = read_jsonl(out / "generation_errors.jsonl")
    manifest = load_json(out / "generation_manifest.json")
    summary = result["summary"]
    assert [row["query_id"] for row in rows] == manifest["selected_query_ids"] == manifest["processed_query_ids"]
    assert manifest["pending_query_ids"] == []
    assert manifest["excluded_query_ids"] == ["query_3", "query_4"]
    assert summary["input_query_count"] == summary["query_count"] + summary["excluded_query_count"] == 5
    assert summary["success_count"] == summary["error_count"] == summary["abstained_count"] == 1
    assert sum(manifest["counts"].values()) == len(rows) == 3
    assert errors == [row for row in rows if row["status"] == "error"]
    assert summary["known_input_tokens"] == sum(row["input_tokens"] for row in rows if row["input_tokens"] is not None)
    for row in rows:
        validate_generation_payload("result", row)


def test_error_mirror_failure_keeps_authoritative_error_result(config, prompt, tmp_path, monkeypatch):
    from pathlib import Path
    original_open = Path.open
    class FailedWriter:
        def __init__(self, stream):
            self.stream = stream
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.stream.close()
        def write(self, text):
            raise OSError("Injected error mirror failure")
    def fail_error_write(self, *args, **kwargs):
        stream = original_open(self, *args, **kwargs)
        if self.name == "generation_errors.jsonl" and args and args[0] == "x":
            return FailedWriter(stream)
        return stream
    monkeypatch.setattr(Path, "open", fail_error_write)
    with pytest.raises(OSError):
        run_generation(config, make_prompts(prompt, 3), output_root=tmp_path,
                       client=MockClient(error=LLMError("timeout", "Timeout", True)))
    out = tmp_path / config["experiment_id"]
    rows = read_jsonl(out / "generation_results.jsonl")
    manifest = load_json(out / "generation_manifest.json")
    assert len(rows) == 1 and rows[0]["status"] == "error"
    assert manifest["status"] == "failed" and manifest["failure_stage"] == "saving_error"
    assert manifest["counts"]["error_count"] == 1
    assert manifest["pending_query_ids"] == ["query_1", "query_2"]

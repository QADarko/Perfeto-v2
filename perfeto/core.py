# Core: thin re-export from perfeto modules for backward compatibility.
from __future__ import annotations

from perfeto import assertions, execution, http, metrics, runners, security, utils
from perfeto.postman import RequestDef, parse_postman_collection, to_request_defs
from perfeto.reporting import save_run_and_report, generate_report
from perfeto.assertions import Assertion, parse_assertions, run_assertions
from perfeto.jsonpath import jsonpath_get

# Constants and paths
PERFETO_DIR = utils.PERFETO_DIR
COLLECTION_FILE = utils.COLLECTION_FILE
ENV_FILE = utils.ENV_FILE
LAST_RUN_FILE = utils.LAST_RUN_FILE
LAST_REPORT_FILE = utils.LAST_REPORT_FILE
REPORTS_DIR = utils.REPORTS_DIR
WORKSPACES_DIR = utils.WORKSPACES_DIR
LAST_API_FILE = utils.LAST_API_FILE
LAST_LOAD_FILE = utils.LAST_LOAD_FILE
LAST_SECURITY_FILE = utils.LAST_SECURITY_FILE
LAST_SUITE_FILE = utils.LAST_SUITE_FILE
LAST_API_REPORT = utils.LAST_API_REPORT
LAST_LOAD_REPORT = utils.LAST_LOAD_REPORT
LAST_SECURITY_REPORT = utils.LAST_SECURITY_REPORT
LAST_SUITE_REPORT = utils.LAST_SUITE_REPORT
DEFAULT_TIMEOUT_S = utils.DEFAULT_TIMEOUT_S
MAX_VUS_CAP = utils.MAX_VUS_CAP

# Utils
get_workspace_paths = utils.get_workspace_paths
die = utils.die
ensure_project = utils.ensure_project
read_json = utils.read_json
write_json = utils.write_json
read_file_b64 = utils.read_file_b64
now_iso = utils.now_iso
ts_for_filename = utils.ts_for_filename
flatten_env = utils.flatten_env
resolve_vars = utils.resolve_vars
render_template = utils.render_template

# HTTP
HttpResult = http.HttpResult
http_request = http.http_request

# Security
SEC_HEADERS = security.SEC_HEADERS
security_scan_from_results = security.security_scan_from_results
posture_signals_from_headers = security.posture_signals_from_headers
enrich_finding_with_posture = security.enrich_finding_with_posture

# Runners
load_project_collection_env = runners.load_project_collection_env
prepare_request = runners.prepare_request
select_requests = runners.select_requests
run_functional = runners.run_functional
run_load = runners.run_load
percentile = runners.percentile

# Reporting (imported above)

# Metrics (intelligence layer)
compute_scores = metrics.compute_scores

# All selected test types in one call
run_selected_tests = execution.run_selected_tests

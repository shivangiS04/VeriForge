"""VeriForge - an autonomous, verification-first coding challenge factory.

2.x adds the Harbor v0.25.x task factory (``veriforge.harbor_factory``): feature tasks
for pallets/click at the organiser-approved commit, proved by execution in Docker and by
Harbor's own nop/oracle runs.

Original pipeline (kept as the offline demo): ingest -> analyze -> generate task ->
reference patch -> independent tests -> isolated validation -> quality scoring ->
variation analysis -> package -> evaluate.
"""

__version__ = "2.0.0"
PROMPT_TEMPLATE_VERSION = "vf-templates/2026.12.1"

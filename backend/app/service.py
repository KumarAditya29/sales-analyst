"""One question in, one Answer out.

question -> mapper (LLM picks a metric, period, dims) -> validate -> pair the other owner's definition when the
question used a bare term -> authorize (role, scope) -> compile (code writes the SQL) -> guard -> run
-> freshness -> Answer. Numbers come from the run step only.
"""
from collections import defaultdict
from pathlib import Path

from app import answer as A
from app import db, requests_log
from app.access.permissions import AccessPolicy
from app.config import ROW_LIMIT
from app.freshness import cut_to, freshness_for, summarize, tables_for
from app.guard.sql_guard import GuardError, validate as guard_validate
from app.mapper.gemini import MapperError
from app.mapper.bare import bare_status
from app.mapper.known_values import KnownValues, load_known_values
from app.mapper.validate import FILTER_DIMS, Plan, Reject, unsupported_dims, validate
from app.semantic.catalog import Catalog, load_catalog
from app.semantic.compiler import CompileError, MetricQuery, compile_query
from app.semantic.periods import AS_OF, DATA_START, LATEST_LABEL, ResolvedPeriod, fiscal_quarter_of, fiscal_year_of, quarter_range

TOTAL_LABEL = "TOTAL (USD, converted)"


class UnknownUser(Exception):
    pass


class UnknownDistributor(Exception):
    pass


class ViewDenied(Exception):
    pass


class AnalystService:
    def __init__(self, mapper, catalog: Catalog | None = None, policy: AccessPolicy | None = None,
                 known: KnownValues | None = None, requests_path: Path | None = None, audit_path: Path | None = None):
        self.mapper = mapper
        self.catalog = catalog or load_catalog()
        self.policy = policy or AccessPolicy.from_warehouse()
        self.known = known or load_known_values()
        self.requests_path, self.audit_path = requests_path, audit_path
        self.allowed_tables = {t for c in self.catalog.ctes.values() for t in c.tables}
        self.base_ctes = set(self.catalog.ctes) | {f"{c.name}_all" for c in self.catalog.ctes.values() if c.scoped}

    # ---- entry point ----------------------------------------------------------------------------------
    def ask(self, user_id: str, question: str) -> A.Answer:
        user = self.policy.user(user_id)
        if user is None:
            raise UnknownUser(user_id)
        ans = self._ask(user, question)
        requests_log.audit(user.user_id, user.role, question, ans.status, [r.metric_id for r in ans.results],
                           ans.request_id, self.audit_path)
        return ans

    def _log(self, user, question, reason, detail) -> str:
        return requests_log.log_request(user.user_id, user.role, question, reason, detail, self.requests_path)

    def _bare(self, user, question, status, sentence, **kw) -> A.Answer:
        return A.Answer(status=status, question=question, user_id=user.user_id, role=user.role, sentence=sentence, **kw)

    def _ask(self, user, question: str) -> A.Answer:
        try:
            out = self.mapper.map(question)
        except MapperError as e:
            if e.code == "mapper_rate_limited":
                return self._bare(user, question, "error", "The language model is over its quota right now, so I can't read the question. Please try again later.")
            rid = self._log(user, question, "mapper_error", {"error": str(e)})
            return self._bare(user, question, "error", "I could not understand that reliably, so I won't guess. I've noted it for the data team.", request_id=rid)

        plan = validate(out, self.catalog, self.known, question)
        if isinstance(plan, Reject):
            denied = self._denied_first(user, question, out)
            if denied:
                return denied
            rid = self._log(user, question, plan.log_reason, {"concept": plan.concept, "mapper": out.model_dump(exclude_none=True)}) if plan.log_reason else None
            return self._bare(user, question, plan.status, plan.message, request_id=rid, options=plan.options)
        return self._answer(user, question, plan)

    def _denied_first(self, user, question: str, out) -> A.Answer | None:
        """Access comes before every question back and every "no definition": a role that may not see the measure, or the place,
        is told so at once instead of being asked for a period or told the measure is undefined. The measure is the one the mapper
        named, or the one whose name or synonym the concept it could not define contains."""
        ids = [i for i in out.metric_ids if i in self.catalog.metrics and not self.catalog.metrics[i].deprecated]
        if not ids and out.requested_concept:
            concept = out.requested_concept.lower()
            ids = [m.id for m in self.catalog.metrics.values()
                   if not m.deprecated and any(s.lower() in concept for s in [m.name, *m.synonyms])]
        filters: dict[str, list[str]] = {}
        for f in out.filters:
            valid = {v.lower(): v for v in self.known.valid(f.dim)} if f.dim in FILTER_DIMS else {}
            filters.setdefault(f.dim, []).extend(valid[v.strip().lower()] for v in f.values if v.strip().lower() in valid)
        for mid in ids:
            m = self.catalog.metrics[mid]
            q = MetricQuery(metric_id=mid, start=DATA_START, end=AS_OF, group_by=[g for g in out.group_by if g in m.dims],
                            filters={d: v for d, v in filters.items() if v and d in m.dims})
            auth = self.policy.authorize(user, q, self.catalog)
            if not auth.allowed:
                rid = self._log(user, question, "denied", {**auth.denial.detail, "code": auth.denial.code, "metric": mid})
                return self._bare(user, question, "denied", auth.denial.message, request_id=rid, can_ask=auth.denial.can_ask)
        return None

    # ---- the answer ---------------------------------------------------------------------------------------
    def _with_pairs(self, plan: Plan, question: str) -> list[MetricQuery]:
        """A bare "sales" shows both owner definitions: add the partner of each metric that has one. The question text
        decides when it can (a bare term forces both, a qualifier forces one); otherwise the mapper's flag does."""
        queries = list(plan.queries)
        have = {q.metric_id for q in queries}
        for q in plan.queries:
            metric = self.catalog.metrics[q.metric_id]
            seen = bare_status(question, metric, self.catalog)
            bare = plan.bare_concept if seen is None else seen
            if bare and metric.pair_with and metric.pair_with not in have:
                queries.append(q.model_copy(update={"metric_id": metric.pair_with}))
                have.add(metric.pair_with)
        return queries

    def _answer(self, user, question: str, plan: Plan) -> A.Answer:
        queries = self._with_pairs(plan, question)
        primary_ids = {q.metric_id for q in plan.queries}
        caveats: list[str] = list(plan.notes)
        runnable: list[tuple[MetricQuery, dict[str, str], list[str]]] = []
        for q in queries:
            m = self.catalog.metrics[q.metric_id]
            if q.metric_id not in primary_ids:
                bad = unsupported_dims(m, q.group_by, q.filters)
                if bad:
                    caveats.append(f"{m.name} ({m.owner}) is also defined but cannot be split by {', '.join(bad)}, so it is not shown.")
                    continue
            auth = self.policy.authorize(user, q, self.catalog)
            if not auth.allowed:
                if q.metric_id in primary_ids:
                    rid = self._log(user, question, "denied", {**auth.denial.detail, "code": auth.denial.code, "metric": q.metric_id})
                    return self._bare(user, question, "denied", auth.denial.message, request_id=rid, can_ask=auth.denial.can_ask)
                caveats.append(f"{m.name} ({m.owner}) is also defined but not shown: {auth.denial.message}")
                continue
            runnable.append((q, auth.scope, auth.labels))

        con = db.connect()
        results, sql_items, definitions = [], [], []
        scope_labels: list[str] = []
        for q, scope, labels in runnable:
            try:
                result, sql_item, definition = self._execute(con, q, scope)
            except CompileError as e:
                if e.code == "period_not_quarter_aligned":
                    return self._bare(user, question, "clarify", f"{e.message} Which fiscal quarter (for example FY2026 Q3) do you want?",
                                      options=self._quarter_options())
                if e.code == "period_too_long":
                    return self._bare(user, question, "clarify", f"{e.message} Which shorter period do you want?",
                                      options=self._quarter_options())
                return self._bare(user, question, "error", e.message)
            except (GuardError, db.QueryTimeout) as e:
                return self._bare(user, question, "error", f"I could not run that safely: {getattr(e, 'message', str(e))}")
            results.append(result)
            sql_items.append(sql_item)
            definitions.append(definition)
            metric = self.catalog.metrics[q.metric_id]
            split_caveats = [c for dim in q.group_by for c in metric.caveats_by_dim.get(dim, [])]
            caveats.extend(c for c in [*metric.caveats, *split_caveats] if c not in caveats)
            scope_labels = sorted(set(scope_labels) | set(labels))

        # freshness: only the regions this question can reach
        used = [q for q, _, _ in runnable]
        domains = sorted({d for q in used for d in self.catalog.domains(q.metric_id)})
        regions = self.policy.regions(user, domains, used[0].filters)
        fresh = freshness_for(con, tables_for(self.catalog, [q.metric_id for q in used]), regions, plan.period.end)
        cut = cut_to(fresh)
        warnings = summarize([f for f in fresh if f.affects_answer])
        notes = summarize([f for f in fresh if f.warning and not f.affects_answer])
        if cut and any(self.catalog.metrics[q.metric_id].requires_quarter_aligned for q in used):
            caveats.append("The target covers the whole quarter but sales only run to the date above, so achievement is understated.")

        label = plan.period.label
        own, extras = self._sentences(results, label)
        sentence = " ".join([*own, *extras]) + A.cut_text(cut)
        return A.Answer(
            status="answered", question=question, user_id=user.user_id, role=user.role, sentence=sentence, results=results,
            definitions=definitions, period=A.PeriodInfo(label=label, start=plan.period.start, end=plan.period.end, cut_to=cut),
            filters=A.FiltersInfo(group_by=used[0].group_by, filters=used[0].filters, scope=scope_labels),
            freshness=fresh, warnings=warnings, notes=notes, caveats=A.drop_repeats(caveats), sql=sql_items,
            pair_note=" ".join(extras) if len(results) > 1 and extras else None,
        )

    @staticmethod
    def _quarter_options() -> list[str]:
        """The last four whole fiscal quarters up to the as-of date, newest first."""
        fy, q = fiscal_year_of(AS_OF), fiscal_quarter_of(AS_OF)
        quarters = []
        while len(quarters) < 4:
            start, end = quarter_range(fy, q)
            if start < DATA_START:
                break
            if end <= AS_OF:
                quarters.append(f"FY{fy} Q{q}")
            fy, q = (fy, q - 1) if q > 1 else (fy - 1, 4)
        return quarters

    def _execute(self, con, q: MetricQuery, scope: dict[str, str]):
        """compile -> guard -> run, for /ask and for the distributor page alike."""
        compiled = compile_query(q, self.catalog, scope)
        sql = guard_validate(compiled.sql, self.allowed_tables, base_ctes=self.base_ctes)
        cols, rows = db.run(con, sql)
        m = self.catalog.metrics[q.metric_id]
        return (self._result(q.metric_id, compiled, cols, rows), A.SqlItem(metric_id=q.metric_id, sql=sql),
                A.Definition(id=m.id, name=m.name, owner=m.owner, source_id=m.source_id, official=m.official, definition=m.definition,
                             formula=m.formula, date_basis=m.date_basis, currency_rule=m.currency_rule))

    # ---- one page per distributor (option E) -------------------------------------------------------------------
    NOT_AVAILABLE = [A.NotAvailable(item="Stock in channel", reason=(
        "No governed definition. It would need an agreed view of sell-in less returns less sell-out, and dealer scans cover enrolled "
        "dealers only. Ask the data team to define it."))]
    VIEW_SECTIONS = {
        "pending_credits": ("Pending credit notes", [("credits_pending", ["credit", "scheme"]), ("credits_pending", [])]),
        "amounts_owed": ("Amounts owed", [("receivables_outstanding", []), ("overdue", []), ("disputed", [])]),
    }

    def distributor_view(self, user_id: str, distributor_id: str) -> A.DistributorView:
        user = self.policy.user(user_id)
        if user is None:
            raise UnknownUser(user_id)
        info = self.policy.dist_info.get(distributor_id)
        if info is None:
            raise UnknownDistributor(distributor_id)
        period = ResolvedPeriod(start=DATA_START, end=AS_OF, label=LATEST_LABEL)
        con = db.connect()
        sections: dict[str, A.Section] = {}
        used: list[MetricQuery] = []
        labels: set[str] = set()
        first_reason: str | None = None
        for key, (title, parts) in self.VIEW_SECTIONS.items():
            qs = [MetricQuery(metric_id=m, start=period.start, end=period.end, group_by=g, filters={"distributor": [distributor_id]}) for m, g in parts]
            reason, runnable = None, []
            for q in qs:
                auth = self.policy.authorize(user, q, self.catalog)
                if not auth.allowed:
                    reason = auth.denial.message
                    break
                outside = [d for d in self.catalog.domains(q.metric_id) if not self.policy.distributor_in_scope(user, d, distributor_id)]
                if outside:
                    reason = (f"Your role ({user.role}) cannot see {distributor_id}: it is outside "
                              f"{self.policy.domain_access(user, outside[0]).label}.")
                    break
                runnable.append((q, auth))
            if reason:
                sections[key] = A.Section(title=title, available=False, reason=reason)
                first_reason = first_reason or reason
                continue
            results, sqls, defs, section_caveats = [], [], [], []
            for q, auth in runnable:
                r, sql_item, d = self._execute(con, q, auth.scope)
                results.append(r)
                sqls.append(sql_item)
                if d.id not in {x.id for x in defs}:
                    defs.append(d)
                section_caveats.extend(c for c in self.catalog.metrics[q.metric_id].caveats if c not in section_caveats)
                labels |= set(auth.labels)
                used.append(q)
            sections[key] = A.Section(title=title, available=True, results=results, definitions=defs, caveats=A.drop_repeats(section_caveats), sql=sqls)
        if not any(s.available for s in sections.values()):
            raise ViewDenied(first_reason or "No access.")
        fresh = freshness_for(con, tables_for(self.catalog, [q.metric_id for q in used]), {info["region"]}, period.end)
        return A.DistributorView(
            distributor=info, sections=sections, not_available=self.NOT_AVAILABLE, scope=sorted(labels), freshness=fresh,
            warnings=summarize([f for f in fresh if f.affects_answer]),
            notes=summarize([f for f in fresh if f.warning and not f.affects_answer]))

    # ---- result shaping -----------------------------------------------------------------------------------
    def _result(self, metric_id: str, compiled, cols: list[str], rows: list[tuple]) -> A.Result:
        m = self.catalog.metrics[metric_id]
        data = [{**dict(zip(cols, r)), "row_type": "data"} for r in rows]
        measures = {x.name: x for x in m.measures}
        columns = [A.Column(name=d, label=d.replace("_", " ").capitalize(), kind="dim") for d in compiled.dims]
        columns += [A.Column(name=x.name, label=x.name.replace("_", " ").capitalize(), kind="measure", unit=x.unit,
                             converted_for_comparison=x.converted_for_comparison) for x in m.measures]
        if "currency" in compiled.dims and any(x.converted_for_comparison for x in measures.values()):
            data = self._add_currency_totals(data, compiled.dims, [x.name for x in m.measures if x.converted_for_comparison])
        return A.Result(metric_id=metric_id, name=m.name, columns=columns, rows=data, truncated=len(rows) >= ROW_LIMIT)

    @staticmethod
    def _add_currency_totals(rows: list[dict], dims: list[str], usd_measures: list[str]) -> list[dict]:
        """Sales is defined in local currency, so a result that spans currencies shows one row per currency plus
        a USD total at the monthly average rate, labelled as converted for comparison."""
        keys = [d for d in dims if d != "currency"]
        groups: dict[tuple, list[dict]] = defaultdict(list)
        for r in rows:
            groups[tuple(r[k] for k in keys)].append(r)
        out = list(rows)
        for key, grp in sorted(groups.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
            if len({r["currency"] for r in grp}) > 1:
                total = {k: v for k, v in zip(keys, key)}
                total.update({"currency": TOTAL_LABEL, "row_type": "total"})
                for name in grp[0]:
                    if name not in total and name != "row_type":
                        total[name] = sum(r[name] for r in grp) if name in usd_measures else None
                out.append(total)
        return out

    def _sentences(self, results: list[A.Result], label: str) -> tuple[list[str], list[str]]:
        """Each result's own sentence (also stored on the result), then the sentences that only make sense about a pair."""
        by_id = {r.metric_id: r for r in results}
        own, extras = [], []
        for r in results:
            dims = [c.name for c in r.columns if c.kind == "dim"]
            r.sentence = A.metric_sentence(r.metric_id, r.name, r.rows, dims, label)
            own.append(r.sentence)
        if "return_rate_season" in by_id and "return_rate_period" in by_id:
            extras.append("The two answer different questions: the Sales Ops rate follows a season's orders and counts their returns whenever "
                          "they come back; the Finance rate counts returns in the period against Sales in the same period.")
        if "sales_gross" in by_id and "net_sales" in by_id:
            g = A.gap_sentence(by_id["sales_gross"].rows, by_id["net_sales"].rows)
            if g:
                extras.append(g)
        return own, extras

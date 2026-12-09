"""Import a checked pairings sheet (listing -> Avixo product) in one go.

The sheet is the one Claude sends for checking (TikTok_FirstWell_pairings_...xlsx), or any sheet with the same column names:
  SKU ID (or Listing ID)   the platform's ID for the sold item (one row per variation)
  Product ID               optional: the listing ID; also paired when the listing has only this one row
  Avixo ID                 the Avixo product ID
  Correct Avixo ID         optional: staff's correction, used instead of Avixo ID. FS-123 = product 123 in FirstStep's Avixo
  Avixo                    optional: FirstWell or FirstStep (which Avixo the ID belongs to; default FirstWell)
  Status                   optional: rows marked "not found" or "OFF only" are skipped unless a correction is filled in
  Market                   optional: TT (default), MY or SG
  Avixo product / TikTok listing / Variation   optional, kept as names
"""
import re

SKIP_STATUS = {'not found', 'off only', 'skip'}
MARKETS = {'TT', 'MY', 'SG'}


class SheetError(Exception):
    pass


def _txt(v):
    if v is None:
        return ''
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return str(v).strip()


def _avixo(raw, default_source):
    """'123' -> ('123', default), 'FS-123' -> ('123', 'firststep'). Returns None when it is not an ID."""
    s = _txt(raw).upper().replace(' ', '')
    m = re.fullmatch(r'(FS-?)?(\d{1,9})', s)
    if not m:
        return None
    return m.group(2), ('firststep' if m.group(1) else default_source)


def parse_sheet(sheets):
    """sheets: {sheet name: rows}. Returns (pairings, skipped). pairings: [{market, item, variation, avixo_id, avixo_source,
    avixo_name, platform_name, status, row}]; skipped: [{row, name, why}]."""
    for rows in sheets.values():
        for hi, r in enumerate(rows[:10]):
            h = [_txt(x).lower() for x in (r or [])]
            if 'avixo id' in h and ('sku id' in h or 'listing id' in h):
                return _parse(rows, hi, h)
    raise SheetError('This is not a pairings sheet. It needs the columns "SKU ID" (or "Listing ID") and "Avixo ID".')


def _parse(rows, hi, h):
    col = lambda *names: next((h.index(n) for n in names if n in h), None)
    c_sku, c_pid, c_aid, c_fix = col('sku id', 'listing id'), col('product id'), col('avixo id'), col('correct avixo id (fill only if wrong)', 'correct avixo id')
    c_src, c_st, c_mkt = col('avixo'), col('status'), col('market')
    c_aname, c_lname, c_var = col('avixo product'), col('tiktok listing', 'listing', 'listing name'), col('variation')
    get = lambda r, c: _txt(r[c]) if c is not None and c < len(r) else ''
    out, skipped, per_listing = [], [], {}
    for n, r in enumerate(rows[hi + 1:], start=hi + 2):
        r = list(r or [])
        sku = get(r, c_sku)
        if not sku:
            continue
        name = get(r, c_lname) + (f" ({get(r, c_var)})" if get(r, c_var) else '')
        market = (get(r, c_mkt) or 'TT').upper()
        if market not in MARKETS:
            skipped.append(dict(row=n, name=name, why=f'Unknown market "{market}" (use TT, MY or SG).')); continue
        default = 'firststep' if get(r, c_src).lower().startswith('firststep') else 'firstwell'
        fix, aid_raw = get(r, c_fix), get(r, c_aid)
        status = get(r, c_st).lower()
        if not fix and status in SKIP_STATUS:
            skipped.append(dict(row=n, name=name, why=f'Marked "{get(r, c_st)}" and no correct Avixo ID filled in.')); continue
        a = _avixo(fix or aid_raw, default)
        if not a:
            skipped.append(dict(row=n, name=name, why='No Avixo ID.' if not (fix or aid_raw) else f'"{fix or aid_raw}" is not an Avixo ID.')); continue
        aid, source = a
        out.append(dict(market=market, item=sku, variation='0', avixo_id=aid, avixo_source=source,
                        avixo_name='' if fix else get(r, c_aname), platform_name=name[:300], status=status or '', row=n))
        pid = get(r, c_pid)
        if pid and pid != sku:
            per_listing.setdefault((market, pid), []).append(out[-1])
    # A listing with only one row (no real variations): also pair the listing ID, so the TikTok product list file matches too.
    for (market, pid), items in per_listing.items():
        if len(items) == 1:
            out.append(dict(items[0], item=pid))
    seen, uniq = set(), []
    for p in out:
        k = (p['market'], p['item'], p['variation'])
        if k not in seen:
            seen.add(k); uniq.append(p)
    return uniq, skipped

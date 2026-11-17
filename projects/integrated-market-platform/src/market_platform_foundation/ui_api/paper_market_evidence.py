"""Asset-aware market observations for internal Paper; no execution authority.

Reads existing owned Kraken streams without subscribing or starting a worker.
REST candles retain their actual receipt availability; receipt times are never
relabeled as exchange quote events. Futures bars stay unavailable until a
dated-contract source with verified timing semantics is integrated.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Mapping
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

NS = 1_000_000_000
PAPER_QUOTE_MAX_AGE_SECONDS = 15
_EQUITY = ('US_EQUITIES', 'US_ETFS')
_INTERVALS = {'1m': 60, '5m': 300, '15m': 900}


def _timestamp(value):
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
            return int(parsed.timestamp() * NS) if parsed.tzinfo is not None else None
        except (ValueError, OverflowError):
            return None
    return value if type(value) is int and value > 0 else None


def _decimal(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() and result > 0 else None
    except (InvalidOperation, ValueError):
        return None


def _minor(value, scale):
    number = _decimal(value)
    scaled = number * scale if number is not None else None
    if scaled is None or scaled != scaled.to_integral_value():
        raise ValueError('PRICE_PRECISION_UNAVAILABLE')
    return int(scaled)


def _unavailable(reason, *, source=None):
    return dict(state='UNAVAILABLE', admissible=False, reason=reason, source=source,
                event_time_ns=None, received_time_ns=None, as_of_time_ns=None)


def _empty_bars(reason, *, source=None):
    return dict(state='UNAVAILABLE', reason=reason, source=source, bars=[], available_time_ns=None)


class PaperMarketEvidence:
    """One source read per envelope; provider failures remain asset-local.

    ``instrument`` is a catalog row or flattened canonical/provider mapping.
    It must preserve the provider ticker separately from the canonical id.
    Quote prices include exact decimal strings and integer prices at
    ``price_scale`` (explicit, or derived from the supplied price increment).
    Bar prices use that same scale; all times are UTC integer nanoseconds.
    """

    def __init__(self, *, crypto=None, kraken_runtime=None, multi=None,
                 equity_quote=None, equity_bars=None, clock=time.time,
                 quote_max_age_seconds=PAPER_QUOTE_MAX_AGE_SECONDS, store_path=None):
        if not 0 < quote_max_age_seconds <= 60:
            raise ValueError('INVALID_QUOTE_MAX_AGE')
        self._crypto, self._runtime, self._multi = crypto, kraken_runtime, multi
        self._equity_quote, self._equity_bars = equity_quote, equity_bars
        self.clock, self._max_age = clock, int(quote_max_age_seconds * NS)
        self._store_path = Path(store_path) if store_path is not None else None

    def _store(self):
        if self._store_path is not None:
            return self._store_path
        directory = os.environ.get('IMP_STATE_DIR')
        return Path(directory) / 'imp-state.sqlite3' if directory and Path(directory).is_absolute() else None

    @staticmethod
    def _collector_lease(db, now):
        rows = db.execute('SELECT run_id,started_ns,heartbeat_ns FROM market_stream_runs '
                          'WHERE closed_ns IS NULL AND lease_until_ns>?', (now,)).fetchall()
        if len(rows) != 1 or not 0 <= now - rows[0]['heartbeat_ns'] <= 120 * NS:
            raise ValueError('CRYPTO_COLLECTOR_NOT_ACTIVE')
        return rows[0]

    def _persisted_crypto_quote(self, key, row, scale, now):
        """Recheck a bounded committed snapshot/delta chain, never start a writer.

        Collector storage contains raw validated observations, not a ready L1
        cache. Rebuilding requires a snapshot from the current active writer,
        all subsequent deltas within 512 records/4 MiB, and no intervening gap.
        The query-only transaction neither migrates nor creates the database.
        """
        path = self._store()
        if path is None or not path.is_file():
            return _unavailable('CRYPTO_STREAM_UNAVAILABLE', source='KRAKEN')
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=.1)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA query_only=ON')
                db.execute('BEGIN')
                lease = self._collector_lease(db, now)
                snapshot = db.execute("SELECT * FROM market_stream_records WHERE provider='KRAKEN' AND symbol=? "
                    "AND capability='CRYPTO_BOOK' AND json_extract(payload_json,'$.message_type')='snapshot' "
                    'ORDER BY received_ns DESC,persisted_ns DESC LIMIT 1', (key,)).fetchone()
                if snapshot is None:
                    return _unavailable('CRYPTO_BOOK_NOT_COLLECTED', source='KRAKEN')
                if snapshot['persisted_ns'] < lease['started_ns']:
                    return _unavailable('CRYPTO_PREVIOUS_CONNECTION_EVIDENCE', source='KRAKEN')
                gap = db.execute('SELECT 1 FROM market_stream_gaps WHERE run_id=? AND start_ns<=? AND end_ns>=? '
                    'AND stream_id IN (?,?,?,?) LIMIT 1', (lease['run_id'], now, snapshot['received_ns'], '',
                    f'KRAKEN:{key}:CRYPTO_BOOK', f'KRAKEN:{key}:CRYPTO_TRADES', 'ALL')).fetchone()
                if gap is not None:
                    return _unavailable('CRYPTO_COLLECTOR_GAP', source='KRAKEN')
                books = db.execute("SELECT * FROM market_stream_records WHERE provider='KRAKEN' AND symbol=? "
                    "AND capability='CRYPTO_BOOK' AND received_ns>=? ORDER BY received_ns,persisted_ns,"
                    "json_extract(payload_json,'$.message_index'),record_id LIMIT 513", (key, snapshot['received_ns'])).fetchall()
                trade = db.execute("SELECT * FROM market_stream_records WHERE provider='KRAKEN' AND symbol=? "
                    "AND capability='CRYPTO_TRADES' ORDER BY event_ns DESC,received_ns DESC LIMIT 1", (key,)).fetchone()
                if trade is None:
                    return _unavailable('CRYPTO_TRADE_NOT_COLLECTED', source='KRAKEN')
                if len(books) > 512 or sum(len(value['payload_json']) for value in [*books, trade]) > 4 * 1024 * 1024:
                    return _unavailable('CRYPTO_BOOK_RECONSTRUCTION_BOUND', source='KRAKEN')
            from ..crypto_market.kraken_book import KrakenBook, iso_ns
            from ..crypto_market.kraken_stream import KrakenStreamRuntime
            first = json.loads(snapshot['payload_json'])
            subscription = first.get('subscription_id')
            parts = str(subscription or '').split(':', 2)
            if len(parts) != 3 or parts[0] != 'kraken' or not parts[1].isdigit():
                return _unavailable('CRYPTO_CONNECTION_IDENTITY_UNAVAILABLE', source='KRAKEN')
            connected = int(parts[1])
            symbol = parts[2]
            if symbol not in (row.get('provider_symbol'), row.get('provider_wsname'), row.get('symbol')):
                return _unavailable('INSTRUMENT_IDENTITY_MISMATCH', source='KRAKEN')
            decimals = row.get('price_decimals')
            quantity_decimals = row.get('base_decimals')
            if type(decimals) is not int or type(quantity_decimals) is not int:
                return _unavailable('CRYPTO_BOOK_PRECISION_UNAVAILABLE', source='KRAKEN')
            book = KrakenBook(key, depth=25, price_decimals=decimals, qty_decimals=quantity_decimals)
            persisted = 0
            for record in books:
                envelope = json.loads(record['payload_json'])
                clocks = envelope.get('clocks') or {}
                raw = dict(envelope.get('raw_payload') or {})
                if (envelope.get('instrument_id') != key or envelope.get('provider_symbol') != symbol or
                        envelope.get('subscription_id') != subscription or
                        envelope.get('persistence_quality', {}).get('checksum') != 'VALID' or
                        clocks.get('event_time_ns') != record['event_ns'] or clocks.get('received_time_ns') != record['received_ns'] or
                        iso_ns(raw.get('timestamp')) != record['event_ns'] or
                        not connected <= record['received_ns'] <= record['persisted_ns'] <= now):
                    return _unavailable('CRYPTO_COLLECTOR_PROVENANCE_INVALID', source='KRAKEN')
                for side in ('bids', 'asks'):
                    raw[side] = [dict(price=Decimal(str(value['price'])), qty=Decimal(str(value['qty']))) for value in raw.get(side, [])]
                kind = envelope.get('message_type')
                if kind == 'snapshot':
                    valid = book.apply_snapshot(raw, received_ns=record['received_ns'], subscription_id=subscription)
                elif kind == 'update':
                    valid = book.apply_update(raw, received_ns=record['received_ns'])
                else:
                    valid = False
                if not valid:
                    return _unavailable('CRYPTO_BOOK_INVALID', source='KRAKEN')
                persisted = max(persisted, record['persisted_ns'])
            payload = json.loads(trade['payload_json'])
            clocks, raw_trade = payload.get('clocks') or {}, payload.get('raw_payload') or {}
            if (payload.get('instrument_id') != key or payload.get('provider_symbol') != symbol or
                    clocks.get('event_time_ns') != trade['event_ns'] or clocks.get('received_time_ns') != trade['received_ns'] or
                    iso_ns(raw_trade.get('timestamp')) != trade['event_ns'] or
                    not connected <= trade['received_ns'] <= trade['persisted_ns'] <= now):
                return _unavailable('CRYPTO_COLLECTOR_PROVENANCE_INVALID', source='KRAKEN')
            # Reuse the same checked quote boundary with isolated in-memory state.
            runtime = KrakenStreamRuntime(resolve=lambda _key: None, start_worker=False)
            runtime.lifecycle.connection_state, runtime.lifecycle.connected_ns = 'CONNECTED', connected
            runtime._symbols[key] = symbol
            runtime._acked = {('trade', symbol): connected, ('book', symbol): connected}
            runtime._books[key] = book
            runtime._trades[key] = [dict(price=raw_trade.get('price'), event_time_ns=trade['event_ns'], received_ns=trade['received_ns'])]
            result = PaperMarketEvidence(kraken_runtime=runtime, clock=self.clock,
                quote_max_age_seconds=self._max_age / NS)._crypto_quote(key, row, scale, now)
            return dict(result, observation_basis='COMMITTED_COLLECTOR_OBSERVATION',
                        persisted_time_ns=max(persisted, trade['persisted_ns']),
                        collector_run_id=lease['run_id'], book_record_id=books[-1]['record_id'], trade_record_id=trade['record_id'])
        except ValueError as exc:
            # The lease verdict is already exact and actionable; do not relabel
            # a missing/expired collector lease as unreadable evidence.
            reason = str(exc)
            return _unavailable(reason if reason == 'CRYPTO_COLLECTOR_NOT_ACTIVE'
                                else 'CRYPTO_COLLECTOR_EVIDENCE_UNAVAILABLE', source='KRAKEN')
        except (OSError, sqlite3.Error, KeyError, TypeError, InvalidOperation):
            return _unavailable('CRYPTO_COLLECTOR_EVIDENCE_UNAVAILABLE', source='KRAKEN')

    def _crypto_service(self):
        if self._crypto is None:
            from .screener_crypto import crypto_screener_service
            self._crypto = crypto_screener_service()
        return self._crypto

    def _kraken(self):
        if self._runtime is not None:
            return self._runtime
        from ..crypto_market import kraken_stream
        return kraken_stream._RUNTIME  # Observe only: never create demand here.

    def _multi_service(self):
        if self._multi is None:
            from .screener_multi import multi_screener_service
            self._multi = multi_screener_service()
        return self._multi

    def _identity(self, instrument_id, universe, instrument):
        if isinstance(instrument_id, Mapping):
            instrument = instrument_id
            instrument_id = instrument.get('instrument_id') or (instrument.get('instrument') or {}).get('instrument_id')
        row = dict(instrument or {})
        if instrument is None and universe == 'CRYPTO':
            row, error = self._crypto_service().row_for(instrument_id)
            if row is None:
                raise ValueError(error or 'UNKNOWN_INSTRUMENT')
        elif instrument is None and universe == 'FUTURES':
            row, error = self._multi_service().row_for(instrument_id, universe=universe)
            if row is None:
                raise ValueError(error or 'UNKNOWN_INSTRUMENT')
        row = dict(row)
        nested = row.pop('instrument', {})
        row = {**nested, **row}
        if row.get('instrument_id') not in (None, instrument_id):
            raise ValueError('INSTRUMENT_IDENTITY_MISMATCH')
        row['instrument_id'] = instrument_id
        return str(instrument_id), row

    @staticmethod
    def _scale(row, universe):
        scale = row.get('price_scale')
        if scale is None:
            tick = _decimal(row.get('price_increment') or row.get('tick_size'))
            if tick is not None:
                scale = 10 ** max(0, -tick.normalize().as_tuple().exponent)
            elif universe in _EQUITY or universe == 'FUTURES':
                scale = 100
        if type(scale) is not int or scale < 1 or scale > 10 ** 12 or str(scale).strip('0') != '1':
            raise ValueError('PRICE_PRECISION_UNAVAILABLE')
        return scale

    def _clock_check(self, event, received, now):
        if event is None or received is None:
            return 'QUOTE_CLOCK_UNAVAILABLE'
        if event > received or received > now:
            return 'QUOTE_FUTURE_CLOCK'
        if now - event > self._max_age or now - received > self._max_age:
            return 'QUOTE_STALE'
        return None

    @staticmethod
    def _prices(last, bid, ask, scale, *, event, received, source, **extra):
        prices = [_decimal(value) for value in (last, bid, ask)]
        if any(value is None for value in prices) or prices[1] >= prices[2]:
            return _unavailable('QUOTE_PRICES_UNAVAILABLE_OR_CROSSED', source=source)
        try:
            values = [_minor(value, scale) for value in prices]
        except ValueError as exc:
            return _unavailable(str(exc), source=source)
        return dict(state='LIVE', admissible=True, reason=None, source=source, provider=source,
                    last_price=str(prices[0]), bid=str(prices[1]), ask=str(prices[2]),
                    last_price_minor=values[0], bid_price_minor=values[1], ask_price_minor=values[2],
                    price_scale=scale, event_time_ns=event, as_of_time_ns=event,
                    received_time_ns=received, **extra)

    def _crypto_quote(self, key, row, scale, now):
        runtime = self._kraken()
        if runtime is None:
            return self._persisted_crypto_quote(key, row, scale, now)
        # Snapshot book, trades, connection and acknowledgements under one runtime lock.
        with runtime._lock:
            if runtime.lifecycle.connection_state != 'CONNECTED':
                return _unavailable('CRYPTO_' + str(runtime.lifecycle.connection_state), source='KRAKEN')
            if row.get('status') != 'ONLINE' or row.get('product_type') != 'SPOT':
                return _unavailable('CRYPTO_PRODUCT_UNAVAILABLE', source='KRAKEN')
            from ..crypto_market.kraken_stream import BOOK, TRADES
            activations = [runtime.subscriptions.activated_at(instrument_id=key, capability=cap) for cap in (BOOK, TRADES)]
            if any(value is None for value in activations):
                return _unavailable('CRYPTO_SUBSCRIPTION_UNVERIFIED', source='KRAKEN')
            book = runtime.state.book_engine_for(key)
            if book is None:
                return _unavailable('CRYPTO_BOOK_UNAVAILABLE', source='KRAKEN')
            if not book.book_state_valid or book.is_crossed or not book.asks:
                return _unavailable('CRYPTO_BOOK_INVALID', source='KRAKEN')
            trades = runtime.state.trades_for(key)
            if not trades:
                return _unavailable('CRYPTO_TRADE_UNAVAILABLE', source='KRAKEN')
            trade = max(trades, key=lambda value: value.get('event_time_ns') or 0)
            clocks = [(trade.get('event_time_ns'), trade.get('received_ns')),
                      (book.last_source_time_ns, book.last_received_time_ns)]
            for event, received in clocks:
                reason = self._clock_check(event, received, now)
                if reason:
                    return _unavailable(reason, source='KRAKEN')
            connected = runtime.lifecycle.connected_ns
            if connected is None or any(received < connected for _event, received in clocks) or any(value < connected for value in activations):
                return _unavailable('CRYPTO_PREVIOUS_CONNECTION_EVIDENCE', source='KRAKEN')
            return self._prices(trade.get('price'), book.bids[0].price, book.asks[0].price, scale,
                                event=min(event for event, _received in clocks),
                                received=max(received for _event, received in clocks), source='KRAKEN',
                                trade_event_time_ns=clocks[0][0], book_event_time_ns=clocks[1][0],
                                trade_received_time_ns=clocks[0][1], book_received_time_ns=clocks[1][1],
                                connection_time_ns=connected, checksum='VALID')

    def ticker_mark(self, instrument_id, *, instrument=None):
        """Valuation mark from the venue's own ticker, never execution evidence.

        A held crypto pair whose book/trade subscription is unacknowledged cannot
        be priced by ``quote``, so the position keeps a restored mark and the whole
        portfolio valuation stays degraded -- blocking entries in *every* universe,
        including US equities. Kraken still quotes that pair, so the mark path reads
        its ticker: the result is ``mark_eligible`` and deliberately never
        ``admissible``, which keeps an order from filling against a REST mark.
        """
        supplied = dict(instrument or {}) or None
        try:
            key, row = self._identity(instrument_id, 'CRYPTO', supplied)
            scale = self._scale(row, 'CRYPTO')
        except ValueError as exc:
            if supplied is None:
                return _unavailable(str(exc), source='KRAKEN')
            # A stored intent can omit the price economics; the catalog row carries them.
            try:
                key, row = self._identity(instrument_id, 'CRYPTO', None)
                scale = self._scale(row, 'CRYPTO')
            except ValueError as catalog_error:
                return _unavailable(str(catalog_error or exc), source='KRAKEN')
        read = self._crypto_service().mark_quote(key)
        if read.get('state') != 'LIVE':
            return _unavailable(read.get('reason') or 'CRYPTO_MARK_UNAVAILABLE', source='KRAKEN')
        age_ns = int(float(read.get('age_seconds') or 0.0) * NS)
        if age_ns > self._max_age:
            return _unavailable('CRYPTO_MARK_STALE', source='KRAKEN')
        prices = [_decimal(read.get(field)) for field in ('price', 'bid', 'ask')]
        if any(value is None for value in prices) or prices[1] >= prices[2]:
            return _unavailable('QUOTE_PRICES_UNAVAILABLE_OR_CROSSED', source='KRAKEN')
        try:
            values = [_minor(value, scale) for value in prices]
        except ValueError as exc:
            return _unavailable(str(exc), source='KRAKEN')
        as_of = _timestamp(read.get('as_of'))
        return dict(state='TICKER', admissible=False, mark_eligible=True, reason=None, source='KRAKEN',
                    provider='KRAKEN', last_price=str(prices[0]), bid=str(prices[1]), ask=str(prices[2]),
                    last_price_minor=values[0], bid_price_minor=values[1], ask_price_minor=values[2],
                    price_scale=scale, age_ns=age_ns, event_time_ns=None, as_of_time_ns=as_of,
                    received_time_ns=as_of)

    @staticmethod
    def _future_blocker(row, now):
        expiry = row.get('expiry') or row.get('expiration')
        try:
            expiration = date.fromisoformat(expiry)
        except (ValueError, TypeError):
            return 'FUTURES_DATED_CONTRACT_REQUIRED'
        if expiration < datetime.fromtimestamp(now / NS, UTC).date():
            return 'FUTURES_CONTRACT_EXPIRED'
        if not row.get('root') or not row.get('provider_symbol') or 'MAIN' in str(row.get('provider_symbol')).upper():
            return 'FUTURES_DATED_CONTRACT_REQUIRED'
        if row.get('tradability') == 'REFERENCE_ONLY':
            return 'FUTURES_CONTRACT_REFERENCE_ONLY'
        return None

    def _provider_quote(self, key, row, universe, scale, now):
        if universe == 'FUTURES':
            reason = self._future_blocker(row, now)
            if reason:
                return _unavailable(reason, source='MOOMOO_OPEND')
            view = self._multi_service().quote_for(key, universe=universe)
        else:
            reader = self._equity_quote
            if reader is None:
                from .screener_projections import screener_service
                reader = screener_service().quote_for
            view = reader(row.get('market_data_id') or row.get('symbol') or key)
        source = 'MOOMOO_OPEND'
        if view.get('state') != 'LIVE':
            return _unavailable(view.get('reason') or 'QUOTE_' + str(view.get('state')), source=source)
        fields = view.get('fields') or {}
        clocks = []
        for name in ('price', 'bid', 'ask'):
            field = fields.get(name) or {}
            event = _timestamp(field.get('as_of_ns')) or _timestamp(field.get('as_of'))
            # Snapshot reads occur now; an explicit receipt clock, if present, wins.
            received = _timestamp(field.get('received_time_ns')) or _timestamp(view.get('received_time_ns')) or now
            reason = self._clock_check(event, received, now)
            if reason:
                return _unavailable(reason, source=source)
            clocks.append((event, received))
        return self._prices(*(fields.get(name, {}).get('value') for name in ('price', 'bid', 'ask')), scale,
                            event=min(value[0] for value in clocks), received=max(value[1] for value in clocks),
                            source=source, session_state=view.get('session_state', 'UNAVAILABLE'))

    def _quote(self, key, row, universe, scale, now):
        try:
            if universe == 'CRYPTO':
                return self._crypto_quote(key, row, scale, now)
            if universe in (*_EQUITY, 'FUTURES'):
                return self._provider_quote(key, row, universe, scale, now)
            return _unavailable('REFERENCE_ONLY_UNIVERSE' if universe == 'BONDS' else 'UNSUPPORTED_UNIVERSE')
        except Exception:  # noqa: BLE001 — no provider failure can create execution evidence.
            return _unavailable('MARKET_PROVIDER_UNAVAILABLE')

    def _session(self, universe, row, quote, now):
        if universe in _EQUITY:
            from .paper_automation import market_session
            return market_session(now / NS)
        day = datetime.fromtimestamp(now / NS, UTC).date().isoformat()
        if universe == 'CRYPTO':
            runtime = self._kraken()
            label = 'CONTINUOUS' if ((runtime is not None and runtime.lifecycle.connection_state == 'CONNECTED') or
                (runtime is None and quote.get('admissible') and quote.get('observation_basis') == 'COMMITTED_COLLECTOR_OBSERVATION')) else (
                str(runtime.lifecycle.connection_state) if runtime is not None else 'UNAVAILABLE')
            if row.get('status') not in (None, 'ONLINE'):
                label = 'UNAVAILABLE'
        elif universe == 'FUTURES':
            label = quote.get('session_state', 'UNAVAILABLE')
            if label not in ('TRADING', 'CLOSED', 'MAINTENANCE'):
                label = 'UNAVAILABLE'
        else:
            label = 'REFERENCE_ONLY' if universe == 'BONDS' else 'UNAVAILABLE'
        return dict(label=label, trading_day=label in ('CONTINUOUS', 'TRADING'), session_date=day,
                    minutes_to_close=None, early_close_metadata='NOT_APPLICABLE')

    def _bars(self, key, row, universe, timeframe, scope, scale, now):
        if universe == 'FUTURES':
            return _empty_bars('FUTURES_BARS_UNVERIFIED', source='MOOMOO_OPEND')
        if universe not in (*_EQUITY, 'CRYPTO'):
            return _empty_bars('REFERENCE_ONLY_UNIVERSE' if universe == 'BONDS' else 'UNSUPPORTED_UNIVERSE')
        try:
            if universe == 'CRYPTO':
                payload = self._crypto_service().bars(key, timeframe)
                state, reason = payload.get('state'), payload.get('reason')
                received = _timestamp(payload.get('received_at'))
                source = payload.get('source_id') or 'KRAKEN_SPOT_OHLC'
                rows = [dict(start_ns=_timestamp(bar.get('start')), end_ns=_timestamp(bar.get('end')),
                             volume=bar.get('exact', {}).get('volume', bar.get('volume')),
                             **{name: bar.get('exact', {}).get(name, bar.get(name)) for name in ('open', 'high', 'low', 'close')})
                        for bar in payload.get('bars', [])]
            else:
                reader = self._equity_bars
                if reader is None:
                    from ..market_data.current_bars import current_bars_service
                    reader = current_bars_service().read
                series = reader(row.get('market_data_id') or row.get('symbol') or key, timeframe=timeframe, scope=scope)
                state, reason = series.state, series.provider_reason or series.reason
                received, source = series.received_ns, 'MOOMOO_OPEND_CUR_KLINE_1M'
                rows = [dict(start_ns=bar.start_ns, end_ns=bar.end_ns, volume=bar.volume,
                             **{name: getattr(bar, name) for name in ('open', 'high', 'low', 'close')}) for bar in series.bars]
            if state not in ('CURRENT', 'SESSION_CLOSED'):
                return _empty_bars(reason or 'BARS_UNAVAILABLE', source=source)
            if received is None or received > now or not rows:
                return _empty_bars('BAR_AVAILABILITY_UNVERIFIED', source=source)
            output = []
            previous = None
            for bar in rows:
                start, end = bar['start_ns'], bar['end_ns']
                if start is None or end is None or not start < end <= received or (previous is not None and start < previous):
                    return _empty_bars('BAR_CLOCK_OR_COMPLETION_INVALID', source=source)
                values = {name: _minor(bar[name], scale) for name in ('open', 'high', 'low', 'close')}
                try:
                    volume = Decimal(str(bar['volume']))
                except InvalidOperation:
                    return _empty_bars('BAR_VOLUME_UNAVAILABLE', source=source)
                if not volume.is_finite() or volume < 0:
                    return _empty_bars('BAR_VOLUME_UNAVAILABLE', source=source)
                if not values['low'] <= min(values['open'], values['close']) <= max(values['open'], values['close']) <= values['high']:
                    return _empty_bars('BAR_OHLC_INVALID', source=source)
                identity = f'{source}:{key}:{timeframe}:{end}'
                output.append(dict(bar_id=identity, normalized_event_id=identity, instrument_id=key,
                    event_time=start, end_time=end, available_time=received,
                    bar_payload={**{name: format(Decimal(str(bar[name])).normalize(), 'f')
                                   for name in ('open', 'high', 'low', 'close')}, 'volume': format(volume.normalize(), 'f')}, **values))
                previous = end
            if universe == 'CRYPTO' and now - rows[-1]['end_ns'] > (_INTERVALS[timeframe] * 2 + 15) * NS:
                return _empty_bars('BARS_STALE', source=source)
            return dict(state=state, reason=reason, source=source, bars=output, price_scale=scale,
                        available_time_ns=received, latest_complete_bar_end_ns=rows[-1]['end_ns'])
        except Exception:  # noqa: BLE001 — malformed/failed providers have no fillable candles.
            return _empty_bars('BARS_UNAVAILABLE')

    def read(self, instrument_id, *, universe, instrument=None, timeframe='1m', scope='EXTENDED'):
        """Return one canonical observation, explicit session and execution blockers."""
        now = int(self.clock() * NS)
        if timeframe not in _INTERVALS:
            raise ValueError('INVALID_PREVIEW_BAR_SCOPE')
        try:
            key, row = self._identity(instrument_id, universe, instrument)
            scale = self._scale(row, universe) if universe in (*_EQUITY, 'CRYPTO', 'FUTURES') else 100
        except ValueError as exc:
            key, row, scale = str(instrument_id), {}, 100
            quote, bars = _unavailable(str(exc)), _empty_bars(str(exc))
        else:
            quote = self._quote(key, row, universe, scale, now)
            bars = self._bars(key, row, universe, timeframe, scope, scale, now)
        session = self._session(universe, row, quote, now)
        blockers = []
        if not quote.get('admissible'):
            blockers.append(quote.get('reason') or 'QUOTE_UNAVAILABLE')
        if bars['state'] not in ('CURRENT', 'SESSION_CLOSED'):
            blockers.append(bars.get('reason') or 'BARS_UNAVAILABLE')
        if session['label'] not in ('CONTINUOUS', 'TRADING', 'REGULAR', 'PREMARKET', 'AFTER_HOURS'):
            blockers.append('MARKET_SESSION_' + session['label'])
        blockers = list(dict.fromkeys(blockers))
        return dict(schema_version='paper-market-evidence/1.0.0', instrument_id=key, universe=universe,
                    observation_time=now, provider=quote.get('source'), price_scale=scale,
                    state='BLOCKED' if blockers else 'READY', reason=blockers[0] if blockers else None,
                    session=session, quote=quote, bars=bars, blockers=blockers)

    def quote(self, instrument_id, *, universe, instrument=None):
        """Read a quote without fetching bars or adding a market subscription."""
        now = int(self.clock() * NS)
        try:
            key, row = self._identity(instrument_id, universe, instrument)
            return self._quote(key, row, universe, self._scale(row, universe), now)
        except ValueError as exc:
            return _unavailable(str(exc))

    def execution_bars(self, instrument_id, *, universe, instrument=None, timeframe='1m', scope='EXTENDED'):
        """Read completed candles without a quote read; availability stays explicit."""
        if timeframe not in _INTERVALS:
            raise ValueError('INVALID_PREVIEW_BAR_SCOPE')
        try:
            key, row = self._identity(instrument_id, universe, instrument)
            return self._bars(key, row, universe, timeframe, scope, self._scale(row, universe), int(self.clock() * NS))
        except ValueError as exc:
            return _empty_bars(str(exc))

    def crypto_trade_bars(self, instrument_id, *, now_ns=None):
        return self.crypto_trade_evidence(instrument_id, now_ns=now_ns)['bars']

    def crypto_trade_evidence(self, instrument_id, *, now_ns=None):
        """Fresh Kraken trade prints as one-print execution bars for the internal Paper simulator.

        Each print is one complete bar at its exact venue price and quantity; availability is its local
        receipt. Prints from a previous connection or subscription, out of clock order or older than the
        quote age are omitted, so a missing or stale stream yields no bar and the order gate fails closed.
        Observe only: no subscription is created here.
        """
        now = int(self.clock() * NS) if now_ns is None else now_ns
        result = dict(instrument_id=str(instrument_id), observed_at_ns=now,
                      source='KRAKEN_TRADE_PRINT', state='UNAVAILABLE', reason_codes=[],
                      examined=0, eligible=0, omitted={}, bars=[])
        def unavailable(reason):
            result['reason_codes'] = [reason]
            return result
        runtime = self._kraken()
        if runtime is None:
            return unavailable('CRYPTO_STREAM_UNAVAILABLE')
        from ..crypto_market.kraken_stream import TRADES
        key = str(instrument_id)
        with runtime._lock:
            connected = runtime.lifecycle.connected_ns
            activated = runtime.subscriptions.activated_at(instrument_id=key, capability=TRADES)
            result.update(connection_state=str(runtime.lifecycle.connection_state),
                          connected_ns=connected, subscription_activated_ns=activated)
            if runtime.lifecycle.connection_state != 'CONNECTED' or connected is None:
                return unavailable('CRYPTO_STREAM_DISCONNECTED')
            if activated is None:
                return unavailable('CRYPTO_TRADES_NOT_ACKNOWLEDGED')
            trades = runtime.state.trades_for(key)
        since = max(connected, activated)
        bars = []
        result['examined'] = len(trades)
        for trade in trades:
            event, received = trade.get('event_time_ns'), trade.get('received_ns')
            price, quantity = _decimal(trade.get('price')), _decimal(trade.get('quantity'))
            reason = self._clock_check(event, received, now)
            if not reason and received < since:
                reason = 'CRYPTO_PRINT_PREVIOUS_CONNECTION_OR_SUBSCRIPTION'
            if not reason and (price is None or quantity is None):
                reason = 'CRYPTO_PRINT_VALUE_INVALID'
            if reason:
                result['omitted'][reason] = result['omitted'].get(reason, 0) + 1
                continue
            value, volume = format(price, 'f'), format(quantity, 'f')
            trade_id = str(trade.get('trade_id'))
            bars.append(dict(available_time=received, event_time=event, instrument_id=key, provider='KRAKEN',
                             source='KRAKEN_TRADE_PRINT', normalized_event_id=f'KRAKEN:{key}:TRADE:{trade_id}',
                             complete=True, volume=volume, volume_basis='VENUE_TRADE_QUANTITY',
                             bar_payload=dict(open=value, high=value, low=value, close=value, volume=volume,
                                              volume_basis='VENUE_TRADE_QUANTITY', complete=True, event_time=event,
                                              provider='KRAKEN', source='KRAKEN_TRADE_PRINT', trade_id=trade_id)))
        bars.sort(key=lambda bar: (bar['available_time'], bar['event_time']))
        result.update(bars=bars, eligible=len(bars), state='AVAILABLE' if bars else 'UNAVAILABLE',
                      reason_codes=[] if bars else sorted(result['omitted']) or ['CRYPTO_NO_TRADE_PRINTS'])
        return result

    def session(self, universe, instrument_id=None, *, instrument=None):
        """Provider/venue session facts; crypto/futures never use the equity close."""
        now = int(self.clock() * NS)
        if universe in _EQUITY or instrument_id is None:
            return self._session(universe, instrument or {}, {}, now)
        key, row = self._identity(instrument_id, universe, instrument)
        quote = self._quote(key, row, universe, self._scale(row, universe), now)
        return self._session(universe, row, quote, now)

    def health(self, *, universe='CRYPTO'):
        """Source transport/capability health, separate from instrument quote admission."""
        if universe != 'CRYPTO':
            return dict(provider='MOOMOO_OPEND', state='UNAVAILABLE', reasons=['USE_UNIVERSE_PROVIDER_HEALTH'])
        runtime = self._kraken()
        if runtime is not None:
            with runtime._lock:
                connection = str(runtime.lifecycle.connection_state)
                return dict(provider='KRAKEN', state='LIVE' if connection == 'CONNECTED' else 'BLOCKED',
                    reasons=[] if connection == 'CONNECTED' else ['CRYPTO_' + connection],
                    transport_state=connection, observation_basis='OWNED_RUNTIME',
                    quote_admission='PER_INSTRUMENT')
        path, now = self._store(), int(self.clock() * NS)
        if path is None or not path.is_file():
            return dict(provider='KRAKEN', state='BLOCKED', reasons=['CRYPTO_STREAM_UNAVAILABLE'], transport_state='UNAVAILABLE')
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=.1)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA query_only=ON')
                db.execute('BEGIN')
                lease = self._collector_lease(db, now)
                caps = {value['capability'] for value in db.execute("SELECT DISTINCT capability FROM market_stream_records "
                    "WHERE provider='KRAKEN' AND persisted_ns>=? AND received_ns>=? AND received_ns<=?",
                    (lease['started_ns'], now - self._max_age, now))}
            reasons = [code for cap, code in [('CRYPTO_BOOK', 'CRYPTO_BOOK_NOT_COLLECTED'),
                ('CRYPTO_TRADES', 'CRYPTO_TRADE_NOT_COLLECTED')] if cap not in caps]
            return dict(provider='KRAKEN', state='BLOCKED' if reasons else 'LIVE', reasons=reasons,
                transport_state='COLLECTING', observation_basis='COMMITTED_COLLECTOR_OBSERVATION',
                collector_run_id=lease['run_id'], quote_admission='PER_INSTRUMENT_REQUIRES_CHECKSUM_CLOCKS_AND_GAP_CHECK')
        except ValueError as exc:
            return dict(provider='KRAKEN', state='BLOCKED', reasons=[str(exc)], transport_state='UNAVAILABLE')
        except (OSError, sqlite3.Error):
            return dict(provider='KRAKEN', state='BLOCKED', reasons=['CRYPTO_COLLECTOR_EVIDENCE_UNAVAILABLE'], transport_state='UNAVAILABLE')

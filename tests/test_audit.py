import contextlib
import datetime
import importlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from fodselsnummer_validation_claim_audit.audit import audit, claims, evidence, main, prose
from fodselsnummer_validation_claim_audit.phrases import FODSELSNUMMERVALIDATION as YES, NOTFODSELSNUMMERVALIDATION as NO, GENERIC_NAMES as NAMES, README_PROSE_BAN

FULLWIDTH = '\uff11\uff15\uff11\uff10\uff18\uff16\uff19\uff15\uff10\uff18\uff18'
ARABIC = '\u0661\u0665\u0661\u0660\u0668\u0666\u0669\u0665\u0660\u0668\u0668'


class Tests(unittest.TestCase):
    def test_lists(self):
        for seq, n in ((YES, 50), (NO, 24), (NAMES, 24)):
            self.assertEqual(len(set(seq)), n)
        self.assertEqual(len(README_PROSE_BAN), 74)
        self.assertEqual(list(README_PROSE_BAN), list(YES) + list(NO))
        self.assertFalse(set(YES) & set(NO) or set(YES) & set(NAMES) or set(NO) & set(NAMES))
        for name in NAMES:
            with self.subTest(name=name):
                self.assertIn(name.replace('_', ' '), YES)
        for phrase in NO:
            with self.subTest(phrase=phrase):
                self.assertTrue(any(x in phrase for x in YES))

    def test_claims(self):
        for phrase in YES:
            with self.subTest(phrase=phrase):
                self.assertTrue(claims(phrase)[0])
        for phrase in NO:
            with self.subTest(phrase=phrase):
                self.assertEqual(claims(phrase), (False, True))
        self.assertEqual(claims('documented fodselsnummer validation claim false'), (True, False))
        self.assertEqual(claims('fodselsnummer validation claim audit'), (True, False))
        self.assertEqual(claims('documented no fodselsnummer validation claim false'), (False, True))
        self.assertEqual(claims(prose('```\nvalidate fodselsnummer\n```')), (False, False))
        self.assertTrue(claims(prose('`validate fodselsnummer`'))[0])
        self.assertEqual(claims('does not validate fodselsnummer'), (False, True))
        self.assertEqual(claims('fodselsnummer'), (False, False))
        self.assertEqual(claims('fodselsnummer number'), (False, False))

    def test_routes_and_live(self):
        for mod in ('fodselsnummer', 'personalid'):
            for source in ('from stdnum.no.' + mod + ' import validate as v\nv(x)',
                           'import stdnum.no.' + mod + ' as v\nv.is_valid(x)',
                           'from stdnum.no import ' + mod + '\n' + mod + '.validate(x)'):
                with self.subTest(source=source):
                    self.assertTrue(evidence(source))
        for source in ('from stdnum.no.fodselsnummer import validate\nvalidate(x)',
                       'from stdnum.no.fodselsnummer import is_valid\nis_valid(x)',
                       'from stdnum.no.fodselsnummer import validate as v\nv(x)',
                       'import stdnum.no.fodselsnummer\nstdnum.no.fodselsnummer.validate(x)',
                       'import stdnum.no.fodselsnummer\nstdnum.no.fodselsnummer.is_valid(x)',
                       'import stdnum\nstdnum.no.fodselsnummer.validate(x)',
                       'import stdnum.no\nstdnum.no.fodselsnummer.validate(x)',
                       'import stdnum.no.fodselsnummer as v\nv.validate(x)',
                       'from stdnum.no import fodselsnummer\nfodselsnummer.is_valid(x)',
                       'from stdnum.no import personalid\npersonalid.validate(x)',
                       'from stdnum.no import personalid\npersonalid.is_valid(x)',
                       'import stdnum.no\nstdnum.no.personalid.validate(x)',
                       'import stdnum\nstdnum.no.personalid.validate(x)'):
            with self.subTest(source=source):
                self.assertTrue(evidence(source))
        for source in ('validate(x)', 'obj.validate(x)',
                       'from stdnum.no.fodselsnummer import validate\ndef validate(x): pass\nvalidate(x)',
                       'stdnum.no.vat.validate(x)',
                       'stdnum.no.personalid.validate(x)',
                       'from stdnum.no import vat\nvat.validate(x)',
                       'from stdnum.no import vat\nvat.is_valid(x)',
                       'import stdnum.no\nstdnum.no.vat.validate(x)',
                       'import stdnum\nstdnum.no.vat.validate(x)'):
            with self.subTest(source=source):
                self.assertFalse(evidence(source))
        try:
            from stdnum.no import fodselsnummer, personalid, vat
            from stdnum import exceptions
        except ImportError:
            self.skipTest('python-stdnum unavailable')
        self.assertIs(personalid, fodselsnummer)
        good = ['15108695088', '151086 95088', '151086-95088', '151086:95088',
                '01019012480', '01019012561', '29020050088', '01015460020',
                '55108695071', '15508695060', '15108695088 ', ' 15108695088',
                '1510869508\u20138', '1510869508\u20148', '151\u00a008695088',
                '151\u200308695088', FULLWIDTH]
        bad = ['15108695077', '01019012481', '99999999999', '00000000000',
               '11111111111', '11111111119', '01019012345', '32029912490',
               '01013050038', '01015060057', '85108695094', '1510869508',
               '151086950880', '', '15108695088\t', '15108695088\n',
               '1510869508\t8', '1510869508\n8', '1510869508\u200b8', '1510869508\x008',
               '1510869508.8', '1510869508_8', '1510869508+8', '15108695088X',
               '1510869508a', ARABIC, None, 15108695088, 15108695088.0,
               b'15108695088', 0, 1.5, True, {'a': 1}, ['15108695077']]
        for v in good:
            with self.subTest(live='valid', v=v):
                self.assertIs(fodselsnummer.is_valid(v), True)
        for v in bad:
            with self.subTest(live='invalid', v=str(v)):
                self.assertIs(fodselsnummer.is_valid(v), False)
        for v in (['15108695088'], ('15108695088',), {'15108695088'}):
            with self.subTest(live='container', v=str(v)):
                self.assertTrue(fodselsnummer.is_valid(v))
        self.assertIs(type(fodselsnummer.is_valid('15108695088')), bool)
        self.assertIs(type(fodselsnummer.is_valid('15108695077')), bool)
        for v, want in (('15108695088', '15108695088'), ('151086 95088', '15108695088'),
                        ('151086-95088', '15108695088'), ('151086:95088', '15108695088'),
                        ('01019012480', '01019012480'), ('01019012561', '01019012561'),
                        ('29020050088', '29020050088'), ('01015460020', '01015460020'),
                        ('55108695071', '55108695071'), ('15508695060', '15508695060'),
                        ('15108695088 ', '15108695088'), (' 15108695088', '15108695088'),
                        ('1510869508\u20138', '15108695088'), ('1510869508\u20148', '15108695088'),
                        ('151\u00a008695088', '15108695088'), ('151\u200308695088', '15108695088'),
                        (FULLWIDTH, '15108695088'), (['15108695088'], '15108695088'),
                        (('15108695088',), '15108695088'), ({'15108695088'}, '15108695088'),
                        ({'15108695088': 1}, '15108695088')):
            with self.subTest(live='validate-return', v=str(v)):
                self.assertEqual(fodselsnummer.validate(v), want)
        for exc, values in ((exceptions.InvalidChecksum,
                             ['15108695077', '01019012481', '01019012470', '11111111111',
                              '99999999999', '00000000001', '11111111119', '01019012345',
                              '01019012340', '01019012399', ['15108695077']]),
                            (exceptions.InvalidComponent,
                             ['32029912490', '31029912451', '29029912473', '29020012461',
                              '72018695058', '15538695030', '85108695094', '01015060057',
                              '01015080082', '01014060029', '01013050038', '01013990057',
                              '00000000000']),
                            (exceptions.InvalidLength,
                             ['1510869508', '151086950880', '1510869508 ', '15108695088\t',
                              '15108695088\n', '1510869508\t8', '1510869508\n8',
                              '1510869508\u200b8', '1510869508\x008', '1510869508.8',
                              '1510869508_8', '1510869508+8', '15108695088X', '',
                              {'a': 1}, {'15108695088': 1, 'x': 2}]),
                            (exceptions.InvalidFormat,
                             ['1510869508a', ARABIC, None, 15108695088, 15108695088.0, 0,
                              1.5, True, b'15108695088'])):
            for v in values:
                with self.subTest(live='exception', v=str(v)):
                    with self.assertRaises(exc) as cm:
                        fodselsnummer.validate(v)
                    self.assertIs(type(cm.exception), exc)
        for v, want in (('151086950', '8'), ('010190124', '8'), ('010190123', '10'),
                        ('111111111', '10'), ('', '0'), ('1', '8'), ('12', '5'),
                        ('151086950a', '8')):
            with self.subTest(live='calc1', v=v):
                self.assertEqual(fodselsnummer.calc_check_digit1(v), want)
        for v, exc in (('15108695a', ValueError), (None, TypeError), (151086950, TypeError)):
            with self.subTest(live='calc1-error', v=str(v)):
                with self.assertRaises(exc) as cm:
                    fodselsnummer.calc_check_digit1(v)
                self.assertIs(type(cm.exception), exc)
        for v, want in (('1510869508', '8'), ('0101901248', '0'), ('', '0'),
                        ('1', '6'), ('1510869508a', '8')):
            with self.subTest(live='calc2', v=v):
                self.assertEqual(fodselsnummer.calc_check_digit2(v), want)
        for v, exc in (('151086950a', ValueError), (None, TypeError), (1510869508, TypeError)):
            with self.subTest(live='calc2-error', v=str(v)):
                with self.assertRaises(exc) as cm:
                    fodselsnummer.calc_check_digit2(v)
                self.assertIs(type(cm.exception), exc)
        for name in ('calc_check_digit', 'calc_check_digits', 'mask', 'check_kps'):
            with self.subTest(live='absent', name=name):
                self.assertFalse(hasattr(fodselsnummer, name))
        for v, want in (('15108695077', '151086 95077'), ('15108695088', '151086 95088'),
                        ('', ' '), ('123', '123 ')):
            with self.subTest(live='format', v=v):
                self.assertEqual(fodselsnummer.format(v), want)
        for v, want in (('151086-95088', 'F'), ('01019012561', 'M'), ('15108695077', 'F')):
            with self.subTest(live='gender', v=v):
                self.assertEqual(fodselsnummer.get_gender(v), want)
        for v, want in (('15108695088', datetime.date(1986, 10, 15)),
                        ('01019012480', datetime.date(1990, 1, 1)),
                        ('55108695071', datetime.date(1986, 10, 15)),
                        ('15508695060', datetime.date(1986, 10, 15)),
                        ('01015460020', datetime.date(1854, 1, 1)),
                        ('29020050088', datetime.date(2000, 2, 29)),
                        ('15108695077', datetime.date(1986, 10, 15))):
            with self.subTest(live='birth-date', v=v):
                self.assertEqual(fodselsnummer.get_birth_date(v), want)
        for v in ('32029912490', '85108695094', '01015060057'):
            with self.subTest(live='birth-date-component', v=v):
                with self.assertRaises(exceptions.InvalidComponent) as cm:
                    fodselsnummer.get_birth_date(v)
                self.assertIs(type(cm.exception), exceptions.InvalidComponent)
        for v, want in (('15108695088', '15108695088'), ('151086 95088', '15108695088'),
                        ('151086-95088', '15108695088'), ('151086:95088', '15108695088'),
                        ('15108695088 ', '15108695088'), ('15108695088\t', '15108695088\t'),
                        ('15108695088\n', '15108695088\n'), ('1510869508.8', '1510869508.8'),
                        ('1510869508\u20138', '15108695088'), ('151\u00a008695088', '15108695088'),
                        ('', '')):
            with self.subTest(live='compact', v=v):
                self.assertEqual(fodselsnummer.compact(v), want)
        self.assertEqual(personalid.validate('15108695088'), '15108695088')
        self.assertIs(personalid.is_valid('15108695088'), True)
        with self.assertRaises(exceptions.InvalidFormat) as cm:
            vat.validate('15108695088')
        self.assertIs(type(cm.exception), exceptions.InvalidFormat)
        self.assertIs(vat.is_valid('15108695088'), False)
        self.assertEqual(vat.validate('NO 995 525 828 MVA'), '995525828MVA')
        self.assertIs(vat, importlib.import_module('stdnum.no.mva'))
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module('stdnum.no.personalid')
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module('stdnum.no.vat')
        inn = importlib.import_module('stdnum.ru.inn')
        with self.assertRaises(exceptions.InvalidLength):
            inn.validate('15108695088')
        self.assertIs(inn.is_valid('15108695088'), False)
        self.assertIs(inn.is_valid('00000000000'), False)
        tk = importlib.import_module('stdnum.tr.tckimlik')
        self.assertEqual(tk.validate('17291716060'), '17291716060')
        self.assertIs(tk.is_valid('11111111110'), True)
        self.assertIs(tk.is_valid('00000000000'), False)
        damm = importlib.import_module('stdnum.damm')
        verhoeff = importlib.import_module('stdnum.verhoeff')
        luhn = importlib.import_module('stdnum.luhn')
        self.assertIs(damm.is_valid('15108695088'), False)
        self.assertIs(damm.is_valid('01019012480'), False)
        self.assertIs(damm.is_valid('11111111111'), False)
        self.assertIs(damm.is_valid('00000000000'), True)
        self.assertIs(verhoeff.is_valid('15108695088'), True)
        self.assertIs(verhoeff.is_valid('01019012480'), False)
        self.assertIs(verhoeff.is_valid('00000000000'), False)
        self.assertIs(luhn.is_valid('15108695088'), False)
        self.assertIs(luhn.is_valid('01019012480'), False)
        self.assertIs(luhn.is_valid('00000000000'), True)
        try:
            import validators
        except ImportError:
            self.skipTest('validators unavailable')
        self.assertFalse(hasattr(validators, 'fodselsnummer'))
        self.assertFalse(hasattr(validators, 'no_fodselsnummer'))
        self.assertFalse(hasattr(validators, 'norwegian_fodselsnummer'))
        self.assertEqual([a for a in dir(validators) if a.startswith('no_')], [])
        self.assertIsInstance(validators.ru_inn('15108695088'), validators.ValidationError)
        self.assertIsInstance(validators.ru_inn('01019012480'), validators.ValidationError)
        self.assertIsInstance(validators.ru_inn('00000000000'), validators.ValidationError)

    def test_generic(self):
        for name in NAMES:
            for src in ('obj.' + name + '(x)', 'from foo import ' + name + ' as f\nf(x)'):
                with self.subTest(src=src):
                    self.assertTrue(evidence(src))
        try:
            import validators
        except ImportError:
            validators = None
        with self.subTest(live='validators-fodselsnummer'):
            if validators is None:
                self.skipTest('validators unavailable')
            self.assertFalse(hasattr(validators, 'fodselsnummer'))
            self.assertFalse(hasattr(validators, 'no_fodselsnummer'))
            self.assertFalse(hasattr(validators, 'norwegian_fodselsnummer'))
        try:
            import idutils
        except ImportError:
            idutils = None
        with self.subTest(live='idutils-is-fodselsnummer'):
            if idutils is None:
                self.skipTest('idutils unavailable')
            self.assertFalse(hasattr(idutils, 'is_fodselsnummer'))
        preds = None
        if idutils is not None:
            preds = [n for n in dir(idutils) if n.startswith('is_')]
            self.assertEqual(len(preds), 48)
        for v, want in (('15108695088', (27, 19, 2)), ('01019012480', (28, 19, 1)),
                        ('00000000000', (28, 19, 1)), ('11111111111', (27, 19, 2)),
                        ('1510869508', (27, 19, 2))):
            with self.subTest(live='partition', v=v):
                if idutils is None:
                    self.skipTest('idutils unavailable')
                none = false = match = 0
                for p in preds:
                    r = getattr(idutils, p)(v)
                    if r is None:
                        none += 1
                    elif r is False:
                        false += 1
                    else:
                        match += 1
                self.assertEqual((none, false, match), want)
        for v, span in (('15108695088', (0, 11)), ('01019012480', (0, 11)),
                        ('00000000000', (0, 11)), ('11111111111', (0, 11)),
                        ('1510869508', (0, 10))):
            with self.subTest(live='is_pmid', v=v):
                if idutils is None:
                    self.skipTest('idutils unavailable')
                self.assertEqual(idutils.is_pmid(v).span(), span)
        for v, span in (('15108695088', (0, 9)), ('11111111111', (0, 10)),
                        ('1510869508', (0, 9))):
            with self.subTest(live='is_gnd', v=v):
                if idutils is None:
                    self.skipTest('idutils unavailable')
                self.assertEqual(idutils.is_gnd(v).span(), span)
        for v in ('01019012480', '00000000000'):
            with self.subTest(live='is_gnd-none', v=v):
                if idutils is None:
                    self.skipTest('idutils unavailable')
                self.assertIsNone(idutils.is_gnd(v))
        for v, want in (('15108695088', ['gnd', 'pmid']), ('01019012480', ['pmid']),
                        ('00000000000', ['pmid']), ('11111111111', ['gnd', 'pmid']),
                        ('1510869508', ['gnd', 'pmid'])):
            with self.subTest(live='detect', v=v):
                if idutils is None:
                    self.skipTest('idutils unavailable')
                self.assertEqual(idutils.detect_identifier_schemes(v), want)
        with self.subTest(live='normalize-to-url'):
            if idutils is None:
                self.skipTest('idutils unavailable')
            self.assertEqual(idutils.normalize_pid('15108695088', 'fodselsnummer'), '15108695088')
            self.assertEqual(idutils.to_url('15108695088', 'fodselsnummer'), '')

    def test_not_evidence(self):
        modules = ['no.mva', 'no.kontonr', 'no.orgnr', 'tr.tckimlik', 'tr.vkn',
                   'luhn', 'verhoeff', 'damm', 'in_.aadhaar', 'cn.uscc', 'au.acn',
                   'au.abn', 'au.tfn', 'cl.rut', 'ru.ogrn', 'ru.inn', 'hr.oib',
                   'de.stnr', 'li.peid', 'cr.cr', 'pe.ruc', 'dk.cpr', 'kr.brn',
                   'co.nit', 'do.cedula', 'gs1_128', 'pt.cc', 'iso7064.mod_11_10',
                   'iso7064.mod_11_2', 'bg.pnf', 'bg.vat', 'be.vat', 'ch.esr',
                   'fi.veronumero', 'cr.cpf', 'gb.nhs', 'isbn', 'pl.nip',
                   'se.orgnr', 'ua.rntrc', 'za.tin', 'ean', 'gb.vat', 'jp.in_',
                   'isin', 'pl.pesel', 'fr.siren', 'nl.bsn', 'es.dni', 'isni', 'cn.ric']
        for mod in modules:
            for method in ('validate', 'is_valid', 'calc_check_digit', 'calc_check_digits'):
                with self.subTest(mod=mod, method=method):
                    self.assertFalse(evidence('import stdnum.' + mod + '\nstdnum.' + mod + '.' + method + '(x)'))
        for method in ('compact', 'calc_check_digit1', 'calc_check_digit2',
                       'format', 'get_gender', 'get_birth_date', 'mask',
                       'calc_check_digit', 'calc_check_digits'):
            with self.subTest(method=method):
                self.assertFalse(evidence('from stdnum.no import fodselsnummer\nfodselsnummer.' + method + '(x)'))
        for method in ('compact', 'calc_check_digit1', 'calc_check_digit2',
                       'format', 'get_gender', 'get_birth_date', 'mask',
                       'calc_check_digit', 'calc_check_digits'):
            with self.subTest(method=method):
                self.assertFalse(evidence('from stdnum.no import personalid\npersonalid.' + method + '(x)'))
        for src in ('import re\nre.match(x,y)', 'import idutils\nidutils.is_pmid(x)',
                    'import idutils\nidutils.is_gnd(x)', 'import idutils\nidutils.is_viaf(x)',
                    'import idutils\nidutils.is_ror(x)', 'import idutils\nidutils.is_handle(x)',
                    'import idutils\nidutils.is_rfc3987_iri(x)', 'import idutils\nidutils.is_email(x)',
                    'import idutils\nidutils.is_url(x)', 'import idutils\nidutils.is_urn(x)',
                    'import idutils\nidutils.is_lsid(x)', 'import validators\nvalidators.isin(x)',
                    'import stdnum.isin as x\nx.from_natid(v)',
                    'from stdnum import verhoeff\nverhoeff.checksum(x)',
                    'from stdnum import luhn\nluhn.checksum(x)',
                    'from stdnum import damm\ndamm.checksum(x)',
                    'from stdnum.iso7064 import mod_11_10\nmod_11_10.calc_check_digit(x)',
                    'from stdnum.iso7064 import mod_11_10\nmod_11_10.validate(x)',
                    'import subprocess\nsubprocess.run(["x"])',
                    '# from stdnum.no.fodselsnummer import validate\n# validate(x)',
                    '"from stdnum.no.fodselsnummer import validate; validate(x)"', 'if !!!'):
            with self.subTest(src=src):
                self.assertFalse(evidence(src))
        try:
            import stdnum
        except ImportError:
            self.skipTest('python-stdnum unavailable')
        for mod in ('cr.cr', 'de.stnr', 'li.peid', 'no.kontonr', 'pe.ruc', 'verhoeff'):
            with self.subTest(live='sibling-docstring', mod=mod):
                self.assertIs(importlib.import_module('stdnum.' + mod).is_valid('15108695088'), True)
        for mod in ('de.stnr', 'li.peid', 'no.kontonr'):
            with self.subTest(live='sibling-second', mod=mod):
                self.assertIs(importlib.import_module('stdnum.' + mod).is_valid('01019012480'), True)
        for mod in ('au.abn', 'cr.cr', 'de.stnr', 'li.peid'):
            with self.subTest(live='sibling-wrong-check', mod=mod):
                self.assertIs(importlib.import_module('stdnum.' + mod).is_valid('15108695077'), True)
        for mod in ('co.nit', 'damm', 'de.stnr', 'do.cedula', 'gs1_128', 'luhn', 'no.kontonr',
                    'pt.cc'):
            with self.subTest(live='sibling-zero', mod=mod):
                self.assertIs(importlib.import_module('stdnum.' + mod).is_valid('00000000000'), True)
        for mod in ('de.stnr', 'dk.cpr', 'kr.brn', 'li.peid', 'tr.vkn'):
            with self.subTest(live='sibling-short', mod=mod):
                self.assertIs(importlib.import_module('stdnum.' + mod).is_valid('1510869508'), True)
        ogrn = importlib.import_module('stdnum.ru.ogrn')
        with self.subTest(live='ogrn-validate'):
            self.assertEqual(ogrn.validate('1022200525819'), '1022200525819')
        with self.subTest(live='ogrn-v11'):
            self.assertIs(ogrn.is_valid('15108695088'), False)
        tk = importlib.import_module('stdnum.tr.tckimlik')
        with self.subTest(live='tckimlik-validate'):
            self.assertEqual(tk.validate('17291716060'), '17291716060')
        with self.subTest(live='tckimlik-repeated'):
            self.assertIs(tk.is_valid('11111111110'), True)
        with self.subTest(live='tckimlik-zero'):
            self.assertIs(tk.is_valid('00000000000'), False)
        try:
            import validators
        except ImportError:
            validators = None
        with self.subTest(live='validators-ru-inn-fodselsnummer'):
            if validators is None:
                self.skipTest('validators unavailable')
            self.assertIsInstance(validators.ru_inn('15108695088'), validators.ValidationError)
            self.assertIsInstance(validators.ru_inn('01019012480'), validators.ValidationError)
            self.assertIsInstance(validators.ru_inn('00000000000'), validators.ValidationError)

    def test_cli(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as ex:
                main(['--version'])
        self.assertEqual(ex.exception.code, 0)
        self.assertEqual(output.getvalue().strip(), '0.1.0')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'README.md').write_text('validate fodselsnummer')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(['audit', tmp, '--json'])
            self.assertEqual(rc, 2)
            payload = json.loads(out.getvalue())
            self.assertEqual(set(payload), {'findings', 'production_evidence', 'test_evidence',
                                            'documents', 'source_files'})
            self.assertEqual(set(payload['findings'][0]), {'id', 'severity', 'message'})
            self.assertEqual(payload['findings'][0]['id'], 'documented-fodselsnummer-validation-claim-false')
            self.assertEqual(payload['findings'][0]['severity'], 'HIGH')
            self.assertIs(payload['production_evidence'], False)
            self.assertIs(payload['test_evidence'], False)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(['audit', tmp, '--verbose'])
            self.assertEqual(rc, 2)
            self.assertIn('Documents: 1; Python files: 0', out.getvalue())
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ex:
                    main(['audit', tmp, '--fail-on', 'MEDIUM'])
            self.assertEqual(ex.exception.code, 1)
            (root / 'README.md').write_text('does not validate fodselsnummer')
            (root / 'x.py').write_text('from stdnum.no.fodselsnummer import validate\nvalidate(x)')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(['audit', tmp, '--json'])
            self.assertEqual(rc, 2)
            self.assertEqual(json.loads(out.getvalue())['findings'][0]['id'],
                             'documented-no-fodselsnummer-validation-claim-false')
            (root / 'README.md').unlink()
            (root / 'x.py').unlink()
            (root / 'docs').mkdir()
            (root / 'docs/a.md').write_text('validate fodselsnummer')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['audit', tmp, '--ignore', 'docs', '--ignore', 'unused']), 0)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['audit', tmp]), 2)
            (root / 'docs/a.md').unlink()
            (root / 'tests').mkdir()
            (root / 'tests/test_impl.py').write_text('from stdnum.no.fodselsnummer import validate\nvalidate(x)')
            (root / 'docs/a.md').write_text('validate fodselsnummer')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(['audit', tmp, '--json'])
            self.assertEqual(json.loads(out.getvalue())['findings'][0]['severity'], 'MEDIUM')
            self.assertEqual(json.loads(out.getvalue())['findings'][0]['id'],
                             'documented-fodselsnummer-validation-claim-false')
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['audit', tmp]), 0)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['audit', tmp, '--fail-on', 'medium']), 2)
            (root / 'tests/test_impl.py').unlink()
            (root / 'docs/a.md').unlink()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(['audit', tmp])
            self.assertEqual((rc, out.getvalue().strip()), (0, 'PASS'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(['audit', tmp, '--verbose'])
            self.assertEqual(rc, 0)
            self.assertIn('PASS', out.getvalue())
            self.assertIn('Documents: 0; Python files: 0', out.getvalue())
        with self.assertRaises(OSError):
            audit('/nonexistent-r343-path')
        with self.assertRaises(OSError):
            audit(Path(__file__).resolve().parents[1] / 'README.md')
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(['audit', '/nonexistent-r343-path']), 1)
        self.assertEqual(audit(Path(__file__).resolve().parents[1])['findings'], [])


if __name__ == '__main__':
    unittest.main()

import unittest
from backend.pairing_import import parse_sheet, SheetError

HEAD = ['Status', 'Product ID', 'SKU ID', 'TikTok listing', 'Variation', 'Avixo', 'Avixo ID', 'Avixo product', 'Note', 'Correct Avixo ID (fill only if wrong)']


class PairingImport(unittest.TestCase):
    def test_rules(self):
        rows = [HEAD,
                ['sure', 'L1', 'S1', 'Zeho Series', 'Lotion', 'FirstWell', 399, 'ZEHO lotion', '', None],
                ['sure', 'L1', 'S2', 'Zeho Series', 'Cream', 'FirstWell', 679, 'ZEHO cream', '', None],
                ['sure', 'L2', 'S3', 'CaHo spray', '', 'FirstStep', '510', 'CAHO', '', None],
                ['check', 'L3', 'S4', 'Buds rub', '30ml', 'FirstWell', 1057, 'Buds tube', '', 'FS-820'],
                ['not found', 'L4', 'S5', 'MediSEP', '', '', '', '', '', None],
                ['OFF only', 'L5', 'S6', 'Hair gel', '', 'FirstStep', 1050, 'Hair Gel (OFF)', '', ''],
                ['not found', 'L6', 'S7', 'Thing', '', '', '', '', '', '777']]
        pairs, skipped = parse_sheet({'Sheet': rows})
        got = {p['item']: (p['avixo_id'], p['avixo_source']) for p in pairs}
        self.assertEqual(got, {'S1': ('399', 'firstwell'), 'S2': ('679', 'firstwell'), 'S3': ('510', 'firststep'), 'L2': ('510', 'firststep'),
                               'S4': ('820', 'firststep'), 'L3': ('820', 'firststep'), 'S7': ('777', 'firstwell'), 'L6': ('777', 'firstwell')})
        self.assertNotIn('L1', got)   # two variations: the listing ID alone cannot say which one
        self.assertEqual(sorted(s['row'] for s in skipped), [6, 7])

    def test_not_a_pairings_sheet(self):
        with self.assertRaises(SheetError):
            parse_sheet({'x': [['Product', 'Qty']]})


if __name__ == '__main__':
    unittest.main()

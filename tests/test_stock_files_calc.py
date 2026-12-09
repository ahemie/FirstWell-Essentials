import datetime as dt
import unittest
from backend.stock_files_calc import detect, calculate, detect, name_match, tokens, FileError


def avixo(prods, when='16/11/2026 03:38 PM'):
    head = [['Firststep'], [], ['Inventory Report'], ['Date', None, when], [], ['ID', 'Category', 'Name', 'Latest Cost Price', 'Wtd Avg Cost Price', 'Price', 'Balance', 'Stock Unit', 'Comments', 'Earliest Expiry']]
    summ = head + [[i, 'Medication', n, 1, 1, 1, bal, 'Box', cm, '01/01/2030'] for i, n, bal, cm in prods]
    me = [[], [], [], [], [], ['ID', 'Category', 'Name', 'a', 'b', 'c', 'Expiry Date', 'Stock Balance']] + \
         [[i, 'Medication', n, 1, 1, 1, e, q] for i, n, q, e in [(prods[0][0], prods[0][1], 5, '01/01/2029'), (prods[0][0], prods[0][1], 5, '01/01/2028')]]
    return {'Summary': summ, 'Multiple Expiry': me}


def shopee(cur, rows):
    h = ['Item ID', 'Product', 'Current Item Status', 'Variation ID', 'Variation Name', 'x', f'Sales (Placed Order) ({cur})', f'Sales (Paid Order) ({cur})', 'Units (Placed Order)', 'Units (Paid Order)']
    return {'Top Performing Products': [h] + [[a, b, 'Normal', c, d, '-', 0, 0, u, u] for a, b, c, d, u in rows]}


class Calc(unittest.TestCase):
    def test_remark_match_and_fefo(self):
        files = [('inventory', 'inv.xlsx', avixo([(1, 'Alpha cream 40ml', 10, 'SG|111|0; MY|222|0')])),
                 ('shopee_sg', 'sg.xlsx', shopee('SGD', [('111', 'Whatever listing', '-', '-', 3)])),
                 ('shopee_my', 'my.xlsx', shopee('MYR', [('222', 'Other', '-', '-', 2)]))]
        r = calculate(files, dt.date(2026, 11, 16))
        row = r['rows'][0]
        self.assertEqual((row['before'], row['total'], row['after']), (10, 5, 5))
        self.assertEqual(row['sold']['shopee_sg'], 3)
        self.assertEqual(row['expiry'], '01/01/2028 x5')
        self.assertEqual(row['check'], '')

    def test_uploaded_firststep_report_is_second_and_kept_separate(self):
        fw = avixo([(1, 'Alpha cream 40ml', 10, 'MY|222|0')])
        fs = avixo([(1, 'Beta gel 15g', 7, ''), (2, 'Alpha cream 40ml', 99, '')], when='20/11/2026 09:00 AM')
        sales = ('shopee_my', 'my.xlsx', shopee('MYR', [('222', 'Alpha listing', '-', '-', 2), ('333', 'Beta gel 15g', '-', '-', 4)]))
        old_ref = dict(label="FirstStep's Avixo", when='01/10/2026', products=[dict(id=1, name='Beta gel 15g', unit='Box', balance=500, batches=[])])
        r = calculate([('inventory', 'fw.xlsx', fw), ('inventory_fs', 'fs.xlsx', fs), sales], dt.date(2026, 11, 20), ref=old_ref)
        # FirstWell's own report first: the Alpha listing is deducted from FirstWell, ID 1 there is Alpha not Beta
        self.assertEqual([(x['id'], x['before'], x['after']) for x in r['rows']], [(1, 10, 8)])
        # the Beta listing is not in FirstWell, so it goes to the FirstStep report, in its own table, with the uploaded stock (7, not 500)
        self.assertEqual([(x['id'], x['name'], x['before'], x['after']) for x in r['ref']['rows']], [(1, 'Beta gel 15g', 7, 3)])
        self.assertEqual(r['ref']['source'], 'upload')
        self.assertEqual(r['ref']['rows'][0]['remark'], 'MY x4 _ Firstwell')   # FirstStep's Avixo remark ends with _ Firstwell
        self.assertNotIn('_ Firstwell', r['rows'][0]['remark'])
        self.assertEqual(r['ref']['when'], '20/11/2026 09:00 AM')
        self.assertEqual(r['unmatched'], [])
        self.assertEqual(r['inventory']['file'], 'fw.xlsx')
        # without the upload the saved copy is used
        r2 = calculate([('inventory', 'fw.xlsx', fw), sales], dt.date(2026, 11, 20), ref=old_ref)
        self.assertEqual(r2['ref']['rows'][0]['before'], 500)

    def test_variation_parent_not_double_counted(self):
        sheets = shopee('SGD', [('9', 'Gel', '-', '-', 3), ('9', 'Gel', '70', '15g', 1), ('9', 'Gel', '71', '60g', 2)])
        files = [('inventory', 'inv.xlsx', avixo([(1, 'Gel 15g', 10, 'SG|9|70'), (2, 'Gel 60g', 10, 'SG|9|71')])), ('shopee_sg', 'sg.xlsx', sheets)]
        r = calculate(files, dt.date(2026, 11, 16))
        self.assertEqual({x['id']: x['total'] for x in r['rows']}, {1: 1, 2: 2})

    def test_name_match_picks_right_size_else_unmatched(self):
        pt = [({'id': 1, 'name': 'Gel 15g'}, tokens('Gel 15g')), ({'id': 2, 'name': 'Gel 60g'}, tokens('Gel 60g'))]
        self.assertEqual(name_match(pt, 'Gel 15g/60g | EXP', '15g')[0]['id'], 1)
        self.assertIsNone(name_match(pt, 'Totally different thing', '')[0])

    def test_unmatched_sale_is_reported_not_dropped(self):
        files = [('inventory', 'inv.xlsx', avixo([(1, 'Alpha cream 40ml', 10, '')])), ('shopee_sg', 'sg.xlsx', shopee('SGD', [('555', 'Mystery item', '-', '-', 4)]))]
        r = calculate(files, dt.date(2026, 11, 16))
        self.assertEqual(r['rows'], [])
        self.assertEqual(r['unmatched'][0]['units'], 4)

    def test_saved_pairing_matches_listing_and_candidates_are_offered(self):
        inv = avixo([(1, 'Alpha cream 40ml', 10, ''), (2, 'Beta gel 15g', 10, '')])
        sheets = shopee('MYR', [('777', 'Totally different wording', '-', '-', 4)])
        files = [('inventory', 'inv.xlsx', inv), ('shopee_my', 'my.xlsx', sheets)]
        r = calculate(files, dt.date(2026, 11, 16))
        u = r['unmatched'][0]
        self.assertEqual((u['market'], u['item'], u['var_key']), ('MY', '777', '0'))
        self.assertEqual({p['id'] for p in r['products']}, {1, 2})
        r2 = calculate(files, dt.date(2026, 11, 16), aliases={('MY', '777', '0'): '2'})
        self.assertEqual(r2['unmatched'], [])
        self.assertEqual(r2['rows'][0]['id'], 2)
        self.assertEqual(r2['rows'][0]['sold']['shopee_my'], 4)
        self.assertEqual(r2['paired'][0]['avixo_name'], 'Beta gel 15g')
        # a pairing to a product that is not in this Avixo report is ignored, not a crash
        r3 = calculate(files, dt.date(2026, 11, 16), aliases={('MY', '777', '0'): '99'})
        self.assertEqual(len(r3['unmatched']), 1)

    def test_candidates_rank_closest_name_first(self):
        pt = [({'id': 1, 'name': 'Alpha cream 40ml'}, tokens('Alpha cream 40ml')), ({'id': 2, 'name': 'Beta gel 15g'}, tokens('Beta gel 15g'))]
        from backend.stock_files_calc import candidates
        c = candidates(pt, 'ALPHA Cream Original 40ml READY STOCK', '')
        self.assertEqual(c[0]['id'], 1)

    def test_one_sg_shop_and_old_sg1_sg2_remarks_count_as_sg(self):
        inv = avixo([(1, 'Alpha cream 40ml', 10, 'SG1|111|0'), (2, 'Beta gel 15g', 10, 'SG2|222|0; SG|555|0')])
        files = [('inventory', 'inv.xlsx', inv),
                 ('shopee_sg', 'a_SG.xlsx', shopee('SGD', [('555', 'x', '-', '-', 1), ('111', 'x', '-', '-', 2), ('222', 'x', '-', '-', 4)]))]
        r = calculate(files, dt.date(2026, 11, 16))
        by = {x['id']: x for x in r['rows']}
        self.assertEqual(by[1]['sold']['shopee_sg'], 2)
        self.assertEqual(by[2]['sold']['shopee_sg'], 5)
        self.assertEqual([c['label'] for c in r['channels']], ['Shopee SG'])

    def test_sales_not_in_the_uploaded_avixo_go_to_firststep_reference_separately(self):
        inv = ('inventory', 'inv.xlsx', avixo([(1, 'Alpha cream 40ml', 10, 'MY|111|0')]))
        sales = ('shopee_my', 'my.xlsx', shopee('MYR', [('111', 'Alpha', '-', '-', 1), ('222', 'Euderm Cream 45g relief', '-', '-', 2),
                                                       ('333', 'Mystery listing', '-', '-', 3), ('444', 'Some wording', '-', '-', 4)]))
        ref = dict(label="FirstStep's Avixo", when='01/11/2026', products=[
            dict(id=349, name='Euderm Cream 45g', unit='Tube', balance=32, batches=[('01/04/2029', 32)]),
            dict(id=911, name='Maltofer-Folate Chewable tab 30s', unit='Box', balance=58, batches=[])])
        r = calculate([inv, sales], dt.date(2026, 11, 18), aliases={('MY', '444', '0'): ('911', 'firststep')}, ref=ref)
        self.assertEqual([(x['id'], x['total']) for x in r['rows']], [(1, 1)])                       # uploaded Avixo only
        self.assertEqual({x['id']: x['after'] for x in r['ref']['rows']}, {349: 30, 911: 54})         # FirstStep kept apart
        self.assertEqual([u['item'] for u in r['unmatched']], ['333'])
        self.assertTrue(r['unmatched'][0]['ref_candidates'] is not None)
        self.assertEqual(r['ref']['rows'][0]['remark'], 'MY x2 _ Firstwell')
        self.assertTrue(any(p['source'] == 'firststep' for p in r['paired']))
        # a FirstStep pairing is never applied to the uploaded report, even when the same ID exists there
        r2 = calculate([inv, sales], dt.date(2026, 11, 18), aliases={('MY', '444', '0'): ('1', 'firststep')}, ref=ref)
        self.assertEqual([(x['id'], x['total']) for x in r2['rows']], [(1, 1)])
        # without the reference everything works as before
        r3 = calculate([inv, sales], dt.date(2026, 11, 18))
        self.assertIsNone(r3['ref']); self.assertEqual(len(r3['unmatched']), 3)

    def test_zero_stock_product_is_taken_from_firststep_when_it_has_it(self):
        inv = ('inventory', 'inv.xlsx', avixo([(1084, 'Ferric -P Iron supplement 15s', 0, 'MY|1|0'), (1016, 'NAN HA 0-12 months 400g', 0, 'MY|2|0'),
                                               (5, 'Alpha cream 40ml', 9, 'MY|3|0')]))
        sales = ('shopee_my', 'my.xlsx', shopee('MYR', [('1', 'Ferric-P', '-', '-', 2), ('2', 'NAN HA', '-', '-', 1), ('3', 'Alpha', '-', '-', 1)]))
        ref = dict(label="FirstStep's Avixo", when='07/12/2026', products=[
            dict(id=525, name='Ferric -P Iron supplement 15s', unit='Box', balance=80, batches=[])])
        r = calculate([inv, sales], dt.date(2026, 12, 7), ref=ref)
        self.assertEqual({x['id']: (x['before'], x['total']) for x in r['rows']}, {5: (9, 1), 1016: (0, 1)})   # NAN HA: not in FirstStep
        self.assertEqual([(x['id'], x['after']) for x in r['ref']['rows']], [(525, 78)])
        self.assertIn("0 stock in the uploaded Avixo", r['ref']['rows'][0]['check'])
        self.assertTrue(any('found in FirstStep' in n and '1084' in n for n in r['notes']))
        self.assertEqual(r['unmatched'], [])

    def test_series_listing_matches_the_variation_product(self):
        inv = ('inventory', 'inv.xlsx', avixo([(399, 'ZEHO ceramide LOTION 280mL', 9, ''), (679, 'ZEHO ceramide CREAM 40g', 9, ''),
                                               (643, 'ZEHO MicroAg+ Cream 40g', 9, '')]))
        head = ['Order ID', 'Order Status', 'SKU ID', 'Product Name', 'Variation', 'Quantity', 'Created Time']
        name = 'Zeho Series | Ceramide Lotion 280ML | Extra Gentle Cleanser 250ML | Micro Ag+ Cream 40G | Ceramide+ Cream 40G'
        orders = {'csv': [head, ['1', 'Shipped', '7', name, 'ZeHo Micro Ag+ Cream 40g', '1', '06/12/2026 18:25:22'],
                          ['1', 'Shipped', '8', name, 'ZeHo Ceramide Lotion 280ml', '1', '06/12/2026 18:25:22']]}
        r = calculate([inv, ('tiktok', 'All_order.csv', orders)], dt.date(2026, 12, 9))
        self.assertEqual(sorted(x['id'] for x in r['rows']), [399, 643])

    def test_off_products_are_not_matched_by_name(self):
        inv = ('inventory', 'inv.xlsx', avixo([(1, 'Buds Hair Gel 50ml (OFF)', 5, ''), (2, 'Buds Hair Gel 50ml', 5, '')]))
        head = ['Order ID', 'Order Status', 'SKU ID', 'Product Name', 'Variation', 'Quantity', 'Created Time']
        orders = {'csv': [head, ['1', 'Shipped', '9', 'Buds for Kids Organics Hair Gel 50ml', 'Default', '1', '06/12/2026 10:00:00']]}
        r = calculate([inv, ('tiktok', 'All_order.csv', orders)], dt.date(2026, 12, 9))
        self.assertEqual([x['id'] for x in r['rows']], [2])
        inv = ('inventory', 'inv.xlsx', avixo([(1, 'Buds Hair Gel 50ml (OFF)', 5, ''), (3, 'Mustela Gel 200ml', 5, '')]))
        r = calculate([inv, ('tiktok', 'All_order.csv', orders)], dt.date(2026, 12, 9))
        self.assertEqual(r['rows'], [])
        self.assertNotIn(1, [c['id'] for c in r['unmatched'][0]['candidates']])

    def test_tiktok_order_export_counts_each_variation(self):
        head = ['Order ID', 'Order Status', 'Order Substatus', 'Cancelation/Return Type', 'Normal or Pre-order', 'SKU ID', 'Seller SKU',
                'Product Name', 'Variation', 'Quantity', 'Sku Quantity of return', 'Created Time']
        orders = {'csv': [head,
            ['1', 'Shipped', '', '', 'Normal', '111', '', 'Zeho Series | Lotion 280ML | Cream 40G', 'Ceramide Lotion 280ML', '1', '0', '06/12/2026 10:00:00'],
            ['1', 'Shipped', '', '', 'Normal', '222', '', 'Zeho Series | Lotion 280ML | Cream 40G', 'Ceramide+ Cream 40G', '2', '1', '06/12/2026 10:00:00'],
            ['2', 'Canceled', '', 'Cancel', 'Normal', '111', '', 'Zeho Series | Lotion 280ML | Cream 40G', 'Ceramide Lotion 280ML', '5', '5', '06/12/2026 11:00:00']]}
        self.assertEqual(detect(orders), 'tiktok_orders')
        inv = ('inventory', 'inv.xlsx', avixo([(399, 'ZEHO ceramide LOTION 280mL', 10, ''), (679, 'ZEHO ceramide+ CREAM 40g', 10, '')]))
        r = calculate([inv, ('tiktok', 'All_order.csv', orders)], dt.date(2026, 12, 9),
                      aliases={('TT', '222', '0'): ('679', 'firstwell')})
        self.assertEqual({x['id']: x['total'] for x in r['rows']}, {399: 1, 679: 1})   # returned 1 of 2; cancelled order skipped
        self.assertEqual(r['sales_date'], '2026-12-06')
        self.assertEqual({x['id']: x['remark'] for x in r['rows']}, {399: '06122026 TT x1', 679: '06122026 TT x1'})

    def test_shopee_ph_file_is_refused(self):
        inv = ('inventory', 'inv.xlsx', avixo([(1, 'Alpha', 10, '')]))
        with self.assertRaisesRegex(FileError, 'Shopee PH'):
            calculate([inv, ('shopee_sg', 'a_PH.xlsx', shopee('PHP', [('1', 'x', '-', '-', 1)]))])
        self.assertEqual([c for c, _ in __import__('backend.stock_files_calc', fromlist=['x']).CHANNELS], ['shopee_my', 'shopee_sg', 'tiktok'])

    def test_lazada_file_is_refused(self):
        inv = ('inventory', 'inv.xlsx', avixo([(1, 'Alpha', 10, '')]))
        laz = {'Sheet1': [['Data Source: Lazada Business Advisor'], ['Product ID']]}
        with self.assertRaisesRegex(FileError, 'Lazada'):
            calculate([inv, ('shopee_my', 'lazada.xlsx', laz)])

    def test_shopee_file_in_the_wrong_box_goes_by_currency(self):
        inv = ('inventory', 'inv.xlsx', avixo([(1, 'Alpha', 10, 'SG|1|0; MY|2|0')]))
        r = calculate([inv, ('shopee_my', 'x_MY.xlsx', shopee('SGD', [('1', 'x', '-', '-', 1)])),
                       ('shopee_sg', 'x_SG.xlsx', shopee('MYR', [('2', 'x', '-', '-', 3)]))])
        self.assertEqual(r['rows'][0]['sold'], {'shopee_my': 3, 'shopee_sg': 1, 'tiktok': 0})
        self.assertTrue(any('counted as Shopee SG' in n for n in r['notes']))
        with self.assertRaises(FileError):     # a Shopee file in the TikTok box is still refused
            calculate([inv, ('tiktok', 'x.xlsx', shopee('MYR', [('2', 'x', '-', '-', 1)]))])

    def test_saved_shopee_links_match_after_remarks(self):
        inv = ('inventory', 'inv.xlsx', avixo([(7, 'Totally different name', 10, '')]))
        r = calculate([inv, ('shopee_my', 'a.xlsx', shopee('MYR', [('99', 'Listing title', '-', '-', 2)]))],
                      saved_links={('MY', '99', '0'): '7', ('MY', '98', '0'): 'FS-5'})
        self.assertEqual((r['rows'][0]['id'], r['rows'][0]['total'], r['rows'][0]['check']), (7, 2, ''))

    def test_saved_link_from_the_other_avixo_goes_by_name_not_id(self):
        # PJ Avixo: Ceravis is 1065. FirstStep Avixo: 1065 is something else and Ceravis is 501.
        inv = ('inventory', 'inv.xlsx', avixo([(1065, 'SMARTBuddy Iron Up 120G', 10, ''), (501, 'Ceravis Gentle Skin Cleanser 300ml', 10, ''),
                                               (938, 'Ivygard Ivy Leaf Drops 6s', 5, '')]))
        r = calculate([inv, ('shopee_my', 'a.xlsx', shopee('MYR', [('11', 'Listing A', '-', '-', 1), ('22', 'Listing B', '-', '-', 2)]))],
                      saved_links={('MY', '11', '0'): ('1065', 'Ceravis Gentle Skin Cleanser 300ml'),
                                   ('MY', '22', '0'): ('FS-938', 'Ivygard Ivy Leaf Drops 6s')})
        self.assertEqual({x['id']: x['total'] for x in r['rows']}, {501: 1, 938: 2})

    def test_needs_inventory_and_known_files(self):
        with self.assertRaises(FileError):
            calculate([('shopee_sg', 'sg.xlsx', shopee('SGD', [('1', 'x', '-', '-', 1)]))])
        self.assertIsNone(detect({'Sheet1': [['hello']]}))


class Remark(unittest.TestCase):
    def test_make_remark(self):
        from backend.stock_files_calc import make_remark
        self.assertEqual(make_remark({'shopee_my': 1, 'shopee_sg': 1}, '2026-11-17'), '17112026 MY x1 SG x1')
        self.assertEqual(make_remark({'shopee_sg': 3, 'tiktok': 0}, '2026-11-17'), '17112026 SG x3')
        self.assertEqual(make_remark({'tiktok': 2}, None), 'TT x2')

    def test_row_remark_and_date(self):
        files = [('inventory', 'inv.xlsx', avixo([(1, 'Alpha cream 40ml', 10, 'SG|111|0; MY|333|0')])),
                 ('shopee_sg', 'parentskudetail.20261117_20261117_SG.xlsx', shopee('SGD', [('111', 'x', '-', '-', 1)])),
                 ('shopee_my', 'parentskudetail.20261117_20261117_MY.xlsx', shopee('MYR', [('333', 'x', '-', '-', 1)]))]
        r = calculate(files, dt.date(2026, 11, 17))
        self.assertEqual(r['sales_date'], '2026-11-17')
        self.assertEqual(r['rows'][0]['remark'], '17112026 MY x1 SG x1')
        self.assertNotIn('app_stock', r['rows'][0])


class RemarkDates(unittest.TestCase):
    def test_each_platform_keeps_its_file_date(self):
        from backend.stock_files_calc import make_remark
        sold = {'shopee_my': 1, 'shopee_sg': 1, 'tiktok': 2}
        sd = {'shopee_my': '2026-11-17', 'shopee_sg': '2026-11-17', 'tiktok': '2026-11-16'}
        self.assertEqual(make_remark(sold, '2026-11-17', sd), '17112026 MY x1 SG x1; 16112026 TT x2')
        self.assertEqual(make_remark(sold, '2026-11-18'), '18112026 MY x1 SG x1 TT x2')

    def test_calculate_returns_slot_dates(self):
        files = [('inventory', 'inv.xlsx', avixo([(1, 'Alpha cream 40ml', 10, 'SG|111|0; MY|333|0')])),
                 ('shopee_sg', 'parentskudetail.20261117_20261117_SG.xlsx', shopee('SGD', [('111', 'x', '-', '-', 1)])),
                 ('shopee_my', 'parentskudetail.20261116_20261116_MY.xlsx', shopee('MYR', [('333', 'x', '-', '-', 1)]))]
        r = calculate(files, dt.date(2026, 11, 17))
        self.assertEqual(r['slot_dates'], {'shopee_sg': '2026-11-17', 'shopee_my': '2026-11-16'})
        self.assertEqual(r['rows'][0]['remark'], '16112026 MY x1; 17112026 SG x1')


if __name__ == '__main__':
    unittest.main()

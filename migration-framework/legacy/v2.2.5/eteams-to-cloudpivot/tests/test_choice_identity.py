import unittest
from pathlib import Path
from pack_chain import native_controls, read_package
from migration_rules import target_signature

class ChoiceIdentity(unittest.TestCase):
    def test_native_four_signatures(self):
        root=Path(__file__).resolve().parents[1]/'assets/cloudpivot_8.6.51'
        protos=native_controls([read_package(root/'native_base_all_controls_8.6.51.zip'),read_package(root/'native_dropdown_8.6.51.zip')])
        for source, expected in [('Select',(7,'DROPDOWN_BOX')),('SelectMultiple',(19,'DROPDOWN_MULTI_BOX')),('RadioBox',(5,'RADIO')),('CheckBox',(6,'CHECKBOX'))]:
            with self.subTest(source=source):
                self.assertEqual(target_signature({'type':source}),expected)
                w,p=protos[expected]
                self.assertEqual((w['type'],p['propertyType']),expected)
        self.assertIsNone(target_signature({'type':'MultiSelect'}))

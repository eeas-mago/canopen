import os
import unittest

import canopen
from canopen.objectdictionary.eds import _signed_int_from_hex
from canopen.utils import pretty_index

from .util import COMPACT_PDO_EDS, COMPACT_PDO_MIXED_EDS, DATATYPES_EDS, SAMPLE_EDS, tmp_file


class TestEDS(unittest.TestCase):

    test_data = {
        "int8": [
            {"hex_str": "7F", "bit_length": 8, "expected": 127},
            {"hex_str": "80", "bit_length": 8, "expected": -128},
            {"hex_str": "FF", "bit_length": 8, "expected": -1},
            {"hex_str": "00", "bit_length": 8, "expected": 0},
            {"hex_str": "01", "bit_length": 8, "expected": 1}
        ],
        "int16": [
            {"hex_str": "7FFF", "bit_length": 16, "expected": 32767},
            {"hex_str": "8000", "bit_length": 16, "expected": -32768},
            {"hex_str": "FFFF", "bit_length": 16, "expected": -1},
            {"hex_str": "0000", "bit_length": 16, "expected": 0},
            {"hex_str": "0001", "bit_length": 16, "expected": 1}
        ],
        "int24": [
            {"hex_str": "7FFFFF", "bit_length": 24, "expected": 8388607},
            {"hex_str": "800000", "bit_length": 24, "expected": -8388608},
            {"hex_str": "FFFFFF", "bit_length": 24, "expected": -1},
            {"hex_str": "000000", "bit_length": 24, "expected": 0},
            {"hex_str": "000001", "bit_length": 24, "expected": 1}
        ],
        "int32": [
            {"hex_str": "7FFFFFFF", "bit_length": 32, "expected": 2147483647},
            {"hex_str": "80000000", "bit_length": 32, "expected": -2147483648},
            {"hex_str": "FFFFFFFF", "bit_length": 32, "expected": -1},
            {"hex_str": "00000000", "bit_length": 32, "expected": 0},
            {"hex_str": "00000001", "bit_length": 32, "expected": 1}
        ],
        "int64": [
            {"hex_str": "7FFFFFFFFFFFFFFF", "bit_length": 64, "expected": 9223372036854775807},
            {"hex_str": "8000000000000000", "bit_length": 64, "expected": -9223372036854775808},
            {"hex_str": "FFFFFFFFFFFFFFFF", "bit_length": 64, "expected": -1},
            {"hex_str": "0000000000000000", "bit_length": 64, "expected": 0},
            {"hex_str": "0000000000000001", "bit_length": 64, "expected": 1}
        ]
    }

    def setUp(self):
        self.od = canopen.import_od(SAMPLE_EDS, 2)

    def test_load_nonexisting_file(self):
        with self.assertRaises(IOError):
            canopen.import_od('/path/to/wrong_file.eds')

    def test_load_unsupported_format(self):
        with self.assertRaisesRegex(ValueError, "'py'"):
            canopen.import_od(__file__)

    def test_load_file_object(self):
        with open(SAMPLE_EDS) as fp:
            od = canopen.import_od(fp)
        self.assertTrue(len(od) > 0)

    def test_load_implicit_nodeid(self):
        # sample.eds has a DeviceComissioning section with NodeID set to 0x10.
        od = canopen.import_od(SAMPLE_EDS)
        self.assertEqual(od.node_id, 16)

    def test_load_implicit_nodeid_fallback(self):
        import io

        # First, remove the NodeID option from DeviceComissioning.
        with open(SAMPLE_EDS) as f:
            lines = [L for L in f.readlines() if not L.startswith("NodeID=")]
        with io.StringIO("".join(lines)) as buf:
            buf.name = "mock.eds"
            od = canopen.import_od(buf)
            self.assertIsNone(od.node_id)

        # Next, try an EDS file without a DeviceComissioning section.
        od = canopen.import_od(DATATYPES_EDS)
        self.assertIsNone(od.node_id)

    def test_load_explicit_nodeid(self):
        od = canopen.import_od(SAMPLE_EDS, node_id=3)
        self.assertEqual(od.node_id, 3)

    def test_load_baudrate(self):
        od = canopen.import_od(SAMPLE_EDS)
        self.assertEqual(od.bitrate, 500_000)

    def test_load_baudrate_fallback(self):
        import io

        # Remove the Baudrate option.
        with open(SAMPLE_EDS) as f:
            lines = [L for L in f.readlines() if not L.startswith("Baudrate=")]
        with io.StringIO("".join(lines)) as buf:
            buf.name = "mock.eds"
            od = canopen.import_od(buf)
            self.assertIsNone(od.bitrate)

    def test_variable(self):
        var = self.od['Producer heartbeat time']
        self.assertIsInstance(var, canopen.objectdictionary.ODVariable)
        self.assertEqual(var.index, 0x1017)
        self.assertEqual(var.subindex, 0)
        self.assertEqual(var.name, 'Producer heartbeat time')
        self.assertEqual(var.data_type, canopen.objectdictionary.UNSIGNED16)
        self.assertEqual(var.access_type, 'rw')
        self.assertFalse(var.is_domain)
        self.assertEqual(var.default, 0)
        self.assertFalse(var.relative)

    def test_relative_variable(self):
        var = self.od['Receive PDO 0 Communication Parameter']['COB-ID use by RPDO 1']
        self.assertTrue(var.relative)
        self.assertEqual(var.default, 512 + self.od.node_id)

    def test_record(self):
        record = self.od['Identity object']
        self.assertIsInstance(record, canopen.objectdictionary.ODRecord)
        self.assertEqual(len(record), 4)
        self.assertEqual(record.index, 0x1018)
        self.assertEqual(record.name, 'Identity object')
        var = record['Vendor-ID']
        self.assertIsInstance(var, canopen.objectdictionary.ODVariable)
        self.assertEqual(var.name, 'Vendor-ID')
        self.assertEqual(var.index, 0x1018)
        self.assertEqual(var.subindex, 1)
        self.assertEqual(var.data_type, canopen.objectdictionary.UNSIGNED32)
        self.assertEqual(var.access_type, 'ro')
        self.assertFalse(var.is_domain)

    def test_record_with_limits(self):
        int8 = self.od[0x3020]
        self.assertEqual(int8.min, 0)
        self.assertEqual(int8.max, 127)
        uint8 = self.od[0x3021]
        self.assertEqual(uint8.min, 2)
        self.assertEqual(uint8.max, 10)
        int32 = self.od[0x3030]
        self.assertEqual(int32.min, -2147483648)
        self.assertEqual(int32.max, -1)
        int64 = self.od[0x3040]
        self.assertEqual(int64.min, -10)
        self.assertEqual(int64.max, +10)

    def test_signed_int_from_hex(self):
        for data_type, test_cases in self.test_data.items():
            for test_case in test_cases:
                with self.subTest(data_type=data_type, test_case=test_case):
                    result = _signed_int_from_hex('0x' + test_case["hex_str"], test_case["bit_length"])
                    self.assertEqual(result, test_case["expected"])

    def test_array_compact_subobj(self):
        array = self.od[0x1003]
        self.assertIsInstance(array, canopen.objectdictionary.ODArray)
        self.assertEqual(array.index, 0x1003)
        self.assertEqual(array.name, 'Pre-defined error field')
        var = array[5]
        self.assertIsInstance(var, canopen.objectdictionary.ODVariable)
        self.assertEqual(var.name, 'Pre-defined error field_5')
        self.assertEqual(var.index, 0x1003)
        self.assertEqual(var.subindex, 5)
        self.assertEqual(var.data_type, canopen.objectdictionary.UNSIGNED32)
        self.assertEqual(var.access_type, 'ro')
        self.assertFalse(var.is_domain)

    def test_explicit_name_subobj(self):
        name = self.od[0x3004].name
        self.assertEqual(name, 'Sensor Status')
        name = self.od[0x3004][1].name
        self.assertEqual(name, 'Sensor Status 1')
        name = self.od[0x3004][3].name
        self.assertEqual(name, 'Sensor Status 3')
        value = self.od[0x3004][3].default
        self.assertEqual(value, 3)

    def test_parameter_name_with_percent(self):
        name = self.od[0x3003].name
        self.assertEqual(name, 'Valve % open')

    def test_compact_subobj_parameter_name_with_percent(self):
        name = self.od[0x3006].name
        self.assertEqual(name, 'Valve 1 % Open')

    def test_sub_index_w_capital_s(self):
        name = self.od[0x3010][0].name
        self.assertEqual(name, 'Temperature')

    def test_dummy_variable(self):
        var = self.od['Dummy0003']
        self.assertIsInstance(var, canopen.objectdictionary.ODVariable)
        self.assertEqual(var.index, 0x0003)
        self.assertEqual(var.subindex, 0)
        self.assertEqual(var.name, 'Dummy0003')
        self.assertEqual(var.data_type, canopen.objectdictionary.INTEGER16)
        self.assertEqual(var.access_type, 'const')
        self.assertFalse(var.is_domain)
        self.assertEqual(len(var), 16)

    def test_dummy_variable_undefined(self):
        with self.assertRaises(KeyError):
            var_undef = self.od['Dummy0001']

    def test_reading_factor(self):
        var = self.od['EDS file extensions']['FactorAndDescription']
        self.assertEqual(var.factor, 0.1)
        self.assertEqual(var.description, "This is the a test description")
        self.assertEqual(var.unit,'mV')
        var2 = self.od['EDS file extensions']['Error Factor and No Description']
        self.assertEqual(var2.description, '')
        self.assertEqual(var2.factor, 1)
        self.assertEqual(var2.unit, '')

    def test_read_domain_object(self):
        var = self.od[0x3063]
        self.assertIsInstance(var, canopen.objectdictionary.ODVariable)
        self.assertEqual(var.index, 0x3063)
        self.assertEqual(var.subindex, 0)
        self.assertEqual(var.name, 'DOMAIN object')
        self.assertEqual(var.data_type, canopen.objectdictionary.UNSIGNED32)
        self.assertEqual(var.access_type, 'rw')
        self.assertTrue(var.is_domain)

    def test_read_domain_subobject(self):
        record = self.od[0x3064]
        var = record[1]
        self.assertIsInstance(var, canopen.objectdictionary.ODVariable)
        self.assertEqual(var.index, 0x3064)
        self.assertEqual(var.subindex, 1)
        self.assertEqual(var.name, 'DOMAIN sub-object')
        self.assertEqual(var.data_type, canopen.objectdictionary.UNSIGNED32)
        self.assertEqual(var.access_type, 'rw')
        self.assertTrue(var.is_domain)

    def test_roundtrip_domain_objects(self):
        # ObjectType==DOMAIN survive an EDS export/import round-trip
        import io
        with io.StringIO() as dest:
            canopen.export_od(self.od, dest, 'eds')
            dest.name = 'mock.eds'
            dest.seek(0)
            od2 = canopen.import_od(dest)
        self.assertFalse(od2['Producer heartbeat time'].is_domain)
        self.assertFalse(od2['Identity object']['Vendor-ID'].is_domain)
        self.assertTrue(od2[0x3063].is_domain)
        self.assertTrue(od2[0x3064][1].is_domain)


    def test_comments(self):
        self.assertEqual(self.od.comments,
                         """
|-------------|
| Don't panic |
|-------------|
""".strip())

    def test_export_eds_to_file(self):
        for suffix in ".eds", ".dcf":
            for implicit in True, False:
                with tmp_file(suffix=suffix) as tmp:
                    dest = tmp.name
                    doctype = None if implicit else suffix[1:]
                    with self.subTest(dest=dest, doctype=doctype):
                        canopen.export_od(self.od, dest, doctype)
                        self.verify_od(dest, doctype)

    def test_export_eds_to_file_unknown_extension(self):
        import io
        for suffix in ".txt", "":
            with tmp_file(suffix=suffix) as tmp:
                dest = tmp.name
                with self.subTest(dest=dest, doctype=None):
                    canopen.export_od(self.od, dest)

                    # The import_od() API has some shortcomings compared to the
                    # export_od() API, namely that it does not take a doctype
                    # parameter. This means it has to be able to deduce the
                    # doctype from its 'source' parameter. In this case, this
                    # is not possible, since we're using an unknown extension,
                    # so we have to do a couple of tricks in order to make this
                    # work.
                    with open(dest, "r") as source:
                        data = source.read()
                    with io.StringIO() as buf:
                        buf.write(data)
                        buf.seek(io.SEEK_SET)
                        buf.name = "mock.eds"
                        self.verify_od(buf, "eds")

    def test_export_eds_unknown_doctype(self):
        import io
        filelike_object = io.StringIO()
        self.addCleanup(filelike_object.close)
        for dest in "filename", None, filelike_object:
            with self.subTest(dest=dest):
                with self.assertRaisesRegex(ValueError, "'unknown'"):
                    canopen.export_od(self.od, dest, doc_type="unknown")
                # Make sure no files are created is a filename is supplied.
                if isinstance(dest, str):
                    with self.assertRaises(FileNotFoundError):
                        os.stat(dest)

    def test_export_eds_to_filelike_object(self):
        import io
        for doctype in "eds", "dcf":
            with io.StringIO() as dest:
                with self.subTest(dest=dest, doctype=doctype):
                    canopen.export_od(self.od, dest, doctype)

                    # The import_od() API assumes the file-like object has a
                    # well-behaved 'name' member.
                    dest.name = f"mock.{doctype}"
                    dest.seek(io.SEEK_SET)
                    self.verify_od(dest, doctype)

    def test_export_eds_to_stdout(self):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()) as f:
            ret = canopen.export_od(self.od, None, "eds")
        self.assertIsNone(ret)

        dump = f.getvalue()
        with io.StringIO(dump) as buf:
            # The import_od() API assumes the TextIO object has a well-behaved
            # 'name' member.
            buf.name = "mock.eds"
            self.verify_od(buf, "eds")


    def verify_od(self, source, doctype):
        exported_od = canopen.import_od(source)

        for index in exported_od:
            self.assertIn(exported_od[index].name, self.od)
            self.assertIn(index, self.od)

        for index in self.od:
            if index < 0x0008:
                # ignore dummies
                continue
            self.assertIn(self.od[index].name, exported_od)
            self.assertIn(index, exported_od)

            actual_object = exported_od[index]
            expected_object = self.od[index]
            self.assertEqual(type(actual_object), type(expected_object))
            self.assertEqual(actual_object.name, expected_object.name)

            if isinstance(actual_object, canopen.objectdictionary.ODVariable):
                expected_vars = [expected_object]
                actual_vars = [actual_object]
            else:
                expected_vars = [expected_object[idx] for idx in expected_object]
                actual_vars = [actual_object[idx] for idx in actual_object]

            for prop in [
                "allowed_baudrates",
                "vendor_name",
                "vendor_number",
                "product_name",
                "product_number",
                "revision_number",
                "order_code",
                "simple_boot_up_master",
                "simple_boot_up_slave",
                "granularity",
                "dynamic_channels_supported",
                "group_messaging",
                "nr_of_RXPDO",
                "nr_of_TXPDO",
                "LSS_supported",
            ]:
                self.assertEqual(getattr(self.od.device_information, prop),
                                 getattr(exported_od.device_information, prop),
                                 f"prop {prop!r} mismatch on DeviceInfo")

            for evar, avar in zip(expected_vars, actual_vars):
                self.assertEqual(getattr(avar, "data_type", None), getattr(evar, "data_type", None),
                                 f" mismatch on {pretty_index(evar.index, evar.subindex)}")
                self.assertEqual(getattr(avar, "default_raw", None), getattr(evar, "default_raw", None),
                                 f" mismatch on {pretty_index(evar.index, evar.subindex)}")
                self.assertEqual(getattr(avar, "min", None), getattr(evar, "min", None),
                                 f" mismatch on {pretty_index(evar.index, evar.subindex)}")
                self.assertEqual(getattr(avar, "max", None), getattr(evar, "max", None),
                                 f" mismatch on {pretty_index(evar.index, evar.subindex)}")
                if doctype == "dcf":
                    self.assertEqual(getattr(avar, "value", None), getattr(evar, "value", None),
                                     f" mismatch on {pretty_index(evar.index, evar.subindex)}")

                self.assertEqual(self.od.comments, exported_od.comments)


class TestCompactPDO(unittest.TestCase):
    """Tests for CompactPDO implicit PDO creation in import_eds."""

    def _load(self, path):
        od = canopen.import_od(path)
        return od

    # --- compact_pdo.eds: CompactPDO=63, NrOfRXPDO=2, NrOfTXPDO=2, no explicit PDOs ---

    def test_implicit_rpdo_created(self):
        od = self._load(COMPACT_PDO_EDS)
        self.assertIn(0x1400, od)
        self.assertIn(0x1401, od)

    def test_implicit_tpdo_created(self):
        od = self._load(COMPACT_PDO_EDS)
        self.assertIn(0x1800, od)
        self.assertIn(0x1801, od)

    def test_sub0_value_equals_bit_length(self):
        # CompactPDO=63 (0x3F), bit_length() = 6
        od = self._load(COMPACT_PDO_EDS)
        self.assertEqual(od[0x1400][0].value, 6)
        self.assertEqual(od[0x1800][0].value, 6)

    def test_all_six_subs_created(self):
        od = self._load(COMPACT_PDO_EDS)
        for sub_idx in range(1, 7):
            self.assertIn(sub_idx, od[0x1400].subindices,
                          f"RPDO comm: sub{sub_idx} missing")
            self.assertIn(sub_idx, od[0x1800].subindices,
                          f"TPDO comm: sub{sub_idx} missing")

    def test_sub_data_types(self):
        from canopen.objectdictionary import datatypes
        od = self._load(COMPACT_PDO_EDS)
        rec = od[0x1400]
        self.assertEqual(rec[1].data_type, datatypes.UNSIGNED32)
        self.assertEqual(rec[2].data_type, datatypes.UNSIGNED8)
        self.assertEqual(rec[3].data_type, datatypes.UNSIGNED16)
        self.assertEqual(rec[4].data_type, datatypes.UNSIGNED8)
        self.assertEqual(rec[5].data_type, datatypes.UNSIGNED16)
        self.assertEqual(rec[6].data_type, datatypes.UNSIGNED8)

    def test_rpdo_sub_names(self):
        od = self._load(COMPACT_PDO_EDS)
        rec = od[0x1400]
        self.assertEqual(rec[1].name, "COB-ID use by RPDO 1")
        self.assertEqual(rec[2].name, "Transmission type")
        self.assertEqual(rec[3].name, "Inhibit time")
        self.assertEqual(rec[4].name, "Reserved")
        self.assertEqual(rec[5].name, "Event timer")
        self.assertEqual(rec[6].name, "SYNC start value")

    def test_tpdo_sub_names(self):
        od = self._load(COMPACT_PDO_EDS)
        rec = od[0x1800]
        self.assertEqual(rec[1].name, "COB-ID use by TPDO 1")
        self.assertEqual(rec[2].name, "Transmission type")
        self.assertEqual(rec[3].name, "Inhibit time")
        self.assertEqual(rec[4].name, "Reserved")
        self.assertEqual(rec[5].name, "Event timer")
        self.assertEqual(rec[6].name, "SYNC start value")

    def test_mapping_record(self):
        # compact_pdo.eds has Granularity=0: mapping is fixed, no mapping records created
        od = self._load(COMPACT_PDO_EDS)
        self.assertNotIn(0x1600, od)
        self.assertNotIn(0x1601, od)
        self.assertNotIn(0x1A00, od)
        self.assertNotIn(0x1A01, od)

    def test_no_extra_pdos_beyond_count(self):
        od = self._load(COMPACT_PDO_EDS)
        # NrOfRXPDO=2, NrOfTXPDO=2 — indices 0x1402, 0x1602, 0x1802, 0x1A02 must not exist
        self.assertNotIn(0x1402, od)
        self.assertNotIn(0x1602, od)
        self.assertNotIn(0x1802, od)
        self.assertNotIn(0x1A02, od)

    # --- sample.eds: CompactPDO=0 — no implicit PDOs should be created ---

    def test_no_implicit_pdos_when_compact_pdo_zero(self):
        od = self._load(SAMPLE_EDS)
        # sample.eds has only PDOs 1-4 explicitly; PDO 5 must not be created
        self.assertNotIn(0x1404, od)
        self.assertNotIn(0x1604, od)
        self.assertNotIn(0x1804, od)
        self.assertNotIn(0x1A04, od)

    # --- compact_pdo_mixed.eds: CompactPDO=33 (0x21=sub1+sub6), NrOfRXPDO=6, NrOfTXPDO=6 ---

    def test_implicit_pdos_5_and_6_exist(self):
        od = self._load(COMPACT_PDO_MIXED_EDS)
        # PDOs 1-4 come from sample.eds explicitly; 5 and 6 are created implicitly
        self.assertIn(0x1404, od)
        self.assertIn(0x1405, od)
        self.assertIn(0x1604, od)
        self.assertIn(0x1605, od)
        self.assertIn(0x1804, od)
        self.assertIn(0x1805, od)
        self.assertIn(0x1A04, od)
        self.assertIn(0x1A05, od)

    def test_no_pdo_7_created(self):
        od = self._load(COMPACT_PDO_MIXED_EDS)
        self.assertNotIn(0x1406, od)
        self.assertNotIn(0x1806, od)

    def test_sparse_mask_sub0_value(self):
        # CompactPDO=33 (0b100001), bit_length() = 6
        od = self._load(COMPACT_PDO_MIXED_EDS)
        self.assertEqual(od[0x1404][0].value, 6)
        self.assertEqual(od[0x1804][0].value, 6)

    def test_sparse_mask_sub1_and_sub6_present(self):
        od = self._load(COMPACT_PDO_MIXED_EDS)
        self.assertIn(1, od[0x1404].subindices)
        self.assertIn(6, od[0x1404].subindices)
        self.assertIn(1, od[0x1804].subindices)
        self.assertIn(6, od[0x1804].subindices)

    def test_sparse_mask_sub2_sub3_sub4_sub5_absent(self):
        od = self._load(COMPACT_PDO_MIXED_EDS)
        for sub_idx in (2, 3, 4, 5):
            self.assertNotIn(sub_idx, od[0x1404].subindices,
                             f"0x1404 sub{sub_idx} should not exist")
            self.assertNotIn(sub_idx, od[0x1804].subindices,
                             f"0x1804 sub{sub_idx} should not exist")

    def test_explicit_pdos_not_overwritten(self):
        # sample.eds has explicit 0x1400 with sub2 named "Transmission type RPDO 1"
        od = self._load(COMPACT_PDO_MIXED_EDS)
        self.assertIn(2, od[0x1400].subindices)
        self.assertEqual(od[0x1400][2].name, "Transmission type RPDO 1")


    def test_granularity_parsed_as_int(self):
        od = self._load(COMPACT_PDO_EDS)
        self.assertEqual(od.device_information.granularity, 0)
        od = self._load(COMPACT_PDO_MIXED_EDS)
        self.assertEqual(od.device_information.granularity, 8)

    def test_no_mapping_records_when_granularity_zero(self):
        # compact_pdo.eds has Granularity=0 — no mapping records should be created
        od = self._load(COMPACT_PDO_EDS)
        self.assertNotIn(0x1600, od)
        self.assertNotIn(0x1601, od)
        self.assertNotIn(0x1A00, od)
        self.assertNotIn(0x1A01, od)

    def test_mapping_subobjects_with_granularity(self):
        # compact_pdo_mixed.eds has Granularity=8 → 64//8 = 8 mapping sub-objects per PDO
        from canopen.objectdictionary import datatypes
        od = self._load(COMPACT_PDO_MIXED_EDS)
        for idx in (0x1604, 0x1605, 0x1A04, 0x1A05):
            self.assertIn(idx, od)
            rec = od[idx]
            for sub_idx in range(1, 9):
                self.assertIn(sub_idx, rec.subindices,
                              f"0x{idx:04X} sub{sub_idx} missing")
                self.assertEqual(rec[sub_idx].data_type, datatypes.UNSIGNED32,
                                 f"0x{idx:04X} sub{sub_idx} data_type wrong")
                self.assertEqual(rec[sub_idx].access_type, "rw",
                                 f"0x{idx:04X} sub{sub_idx} access_type wrong")

    def test_export_compact_roundtrip(self):
        import io
        od = self._load(COMPACT_PDO_EDS)
        buf = io.StringIO()
        canopen.export_od(od, buf, "eds")
        content = buf.getvalue()
        # Compact-implicit comm records must not appear as explicit sections
        self.assertNotIn("[1400]", content)
        self.assertNotIn("[1401]", content)
        self.assertNotIn("[1800]", content)
        self.assertNotIn("[1801]", content)
        self.assertIn("CompactPDO", content)
        # Re-import must recreate the implicit PDO comm records from CompactPDO + NrOf*PDO
        buf.seek(0)
        buf.name = "mock.eds"
        od2 = canopen.import_od(buf)
        self.assertIn(0x1400, od2)
        self.assertIn(0x1401, od2)
        self.assertIn(0x1800, od2)
        self.assertIn(0x1801, od2)
        self.assertEqual(od2[0x1400][0].value, 6)
        self.assertEqual(od2.device_information.compact_pdo, 63)

    def test_export_compact_mixed_roundtrip(self):
        import io
        od = self._load(COMPACT_PDO_MIXED_EDS)
        buf = io.StringIO()
        canopen.export_od(od, buf, "eds")
        content = buf.getvalue()
        # Explicit PDO comm records must be exported
        self.assertIn("[1400]", content)
        self.assertIn("[1403]", content)
        # Compact-implicit comm records must NOT be exported
        self.assertNotIn("[1404]", content)
        self.assertNotIn("[1405]", content)
        # Explicit mapping records must be exported
        self.assertIn("[1600]", content)
        self.assertIn("[1603]", content)
        # Compact-implicit mapping records (empty) must NOT be exported
        self.assertNotIn("[1604]", content)
        self.assertNotIn("[1605]", content)
        # Re-import must recreate compact PDOs 5 and 6
        buf.seek(0)
        buf.name = "mock.eds"
        od2 = canopen.import_od(buf)
        self.assertIn(0x1404, od2)
        self.assertIn(0x1405, od2)
        self.assertEqual(od2.device_information.compact_pdo, 33)


if __name__ == "__main__":
    unittest.main()

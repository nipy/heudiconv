from __future__ import annotations

import datetime
from glob import glob
import json
import os.path as op
from pathlib import Path
from typing import Any
import warnings

import pydicom as dcm
import pytest

from heudiconv.cli.run import main as runner
from heudiconv.convert import nipype_convert
from heudiconv.dicoms import (
    create_seqinfo,
    dw,
    embed_dicom_and_nifti_metadata,
    get_datetime_from_dcm,
    get_datetime_strings_from_dcm,
    get_file_timings,
    get_reproducible_int,
    group_dicoms_into_seqinfos,
    parse_private_csa_header,
    wrapper_from_file,
)

from .utils import TEST_DICOM_PATHS, TESTS_DATA_PATH, make_timed_dicoms

# An enhanced (multiframe) DICOM of a scout from Siemens XA30, with 3 frames,
# each in its own orientation
XA30_ENHANCED_DCM_PATH = op.join(
    TESTS_DATA_PATH,
    "MRI_102TD_PHA_S.MR.Chen_Matthews_1.3.1.2022.11.16.15.50.20.357.31204541.dcm",
)

# Public: Private DICOM tags
DICOM_FIELDS_TO_TEST = {"ProtocolName": "tProtocolName"}


def test_private_csa_header(tmp_path: Path) -> None:
    dcm_file = op.join(TESTS_DATA_PATH, "axasc35.dcm")
    dcm_data = dcm.dcmread(dcm_file, stop_before_pixels=True)
    for pub, priv in DICOM_FIELDS_TO_TEST.items():
        # ensure missing public tag
        with pytest.raises(AttributeError):
            getattr(dcm, pub)
        # ensure private tag is found
        assert parse_private_csa_header(dcm_data, pub, priv) != ""
        # and quickly run heudiconv with no conversion
        runner(
            ["--files", dcm_file, "-c", "none", "-f", "reproin", "-o", str(tmp_path)]
        )


def test_embed_dicom_and_nifti_metadata(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Test dcmstack's additional fields"""
    monkeypatch.chdir(tmp_path)
    # set up testing files
    dcmfiles = [op.join(TESTS_DATA_PATH, "axasc35.dcm")]
    infofile = "infofile.json"

    out_prefix = str(tmp_path / "nifti")
    # 1) nifti does not exist -- no longer supported
    with pytest.raises(NotImplementedError):
        embed_dicom_and_nifti_metadata(dcmfiles, out_prefix + ".nii.gz", infofile, None)

    # we should produce nifti using our "standard" ways
    nipype_out, prov_file = nipype_convert(
        dcmfiles,
        prefix=out_prefix,
        with_prov=False,
        bids_options=None,
        tmpdir=str(tmp_path),
    )
    niftifile = nipype_out.outputs.converted_files

    assert op.exists(niftifile)
    # 2) nifti exists
    embed_dicom_and_nifti_metadata(dcmfiles, niftifile, infofile, None)
    assert op.exists(infofile)
    with open(infofile) as fp:
        out2 = json.load(fp)

    # 3) with existing metadata
    bids = {"existing": "data"}
    embed_dicom_and_nifti_metadata(dcmfiles, niftifile, infofile, bids)
    with open(infofile) as fp:
        out3 = json.load(fp)

    assert out3.pop("existing") == "data"
    assert out3 == out2


def test_group_dicoms_into_seqinfos() -> None:
    """Tests for group_dicoms_into_seqinfos"""

    # 1) Check that it works for PhoenixDocuments:
    # set up testing files
    dcmfolder = op.join(TESTS_DATA_PATH, "Phoenix")
    dcmfiles = glob(op.join(dcmfolder, "*", "*.dcm"))

    seqinfo = group_dicoms_into_seqinfos(dcmfiles, "studyUID", flatten=True)

    assert type(seqinfo) is dict
    assert len(seqinfo) == len(dcmfiles)
    assert [s.series_description for s in seqinfo] == [
        "AAHead_Scout_32ch-head-coil",
        "PhoenixZIPReport",
    ]


@pytest.mark.ai_generated
@pytest.mark.parametrize(
    "sop_class",
    [
        pytest.param(dcm.uid.UID("1.2.840.10008.5.1.4.1.1.11.1"), id="gsps"),
        pytest.param(dcm.uid.UID("1.2.840.10008.5.1.4.1.1.66"), id="raw-data"),
    ],
)
@pytest.mark.parametrize("non_image_first", [False, True])
def test_non_image_dicom_does_not_hide_mr_series(
    tmp_path: Path, sop_class: dcm.uid.UID, non_image_first: bool
) -> None:
    study_uid, series_uid = dcm.uid.generate_uid(), dcm.uid.generate_uid()

    def write_dicom(
        name: str, uid: dcm.uid.UID, slice_number: int | None = None
    ) -> str:
        path = tmp_path / name
        meta = dcm.dataset.FileMetaDataset()
        meta.MediaStorageSOPClassUID = uid
        meta.MediaStorageSOPInstanceUID = dcm.uid.generate_uid()
        meta.TransferSyntaxUID = dcm.uid.ExplicitVRLittleEndian
        dataset = dcm.dataset.FileDataset(
            str(path),
            {},
            file_meta=meta,
            preamble=b"\0" * 128,
            is_implicit_VR=False,
            is_little_endian=True,
        )
        dataset.SOPClassUID = uid
        dataset.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
        dataset.StudyInstanceUID = study_uid
        dataset.SeriesInstanceUID = series_uid
        dataset.SeriesNumber = 1401
        dataset.ProtocolName = "DTI"
        dataset.Modality = "MR"
        if slice_number is not None:
            dataset.InstanceNumber = slice_number + 1
            dataset.Rows = dataset.Columns = 4
            dataset.PixelSpacing = [1, 1]
            dataset.SliceThickness = 1
            dataset.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
            dataset.ImagePositionPatient = [0, 0, float(slice_number)]
            dataset.SamplesPerPixel = 1
            dataset.PhotometricInterpretation = "MONOCHROME2"
            dataset.BitsAllocated = dataset.BitsStored = 16
            dataset.HighBit = 15
            dataset.PixelRepresentation = 0
            dataset.PixelData = b"\0\0" * 16
        dataset.save_as(path)
        return str(path)

    mr_image_storage = dcm.uid.UID("1.2.840.10008.5.1.4.1.1.4")
    images = [write_dicom(f"IM_{i}", mr_image_storage, i) for i in range(3)]
    non_image = write_dicom("NON_IMAGE", sop_class)
    files = [non_image, *images] if non_image_first else [*images, non_image]
    seqinfos = group_dicoms_into_seqinfos(files, "studyUID", flatten=True)

    assert len(seqinfos) == 1
    seqinfo, grouped_files = next(iter(seqinfos.items()))
    assert seqinfo.series_id == "1401-DTI"
    assert seqinfo.series_files == 3
    assert grouped_files == images


def test_custom_seqinfo() -> None:
    """Tests for custom seqinfo extraction"""

    from heudiconv.heuristics.convertall_custom import custom_seqinfo

    dcmfiles = glob(op.join(TESTS_DATA_PATH, "phantom.dcm"))

    seqinfos = group_dicoms_into_seqinfos(
        dcmfiles, "studyUID", flatten=True, custom_seqinfo=custom_seqinfo
    )  # type: ignore

    seqinfo = list(seqinfos.keys())[0]

    assert hasattr(seqinfo, "custom")
    assert isinstance(seqinfo.custom, tuple)
    assert len(seqinfo.custom) == 2
    assert seqinfo.custom[1] == dcmfiles[0]


def test_get_datetime_from_dcm_from_acq_date_time() -> None:
    typical_dcm = dcm.dcmread(
        op.join(TESTS_DATA_PATH, "phantom.dcm"), stop_before_pixels=True
    )

    # do we try to grab from AcquisitionDate/AcquisitionTime first when available?
    dt = get_datetime_from_dcm(typical_dcm)
    assert dt == datetime.datetime.strptime(
        typical_dcm.get("AcquisitionDate") + typical_dcm.get("AcquisitionTime"),
        "%Y%m%d%H%M%S.%f",
    )


def test_get_datetime_from_dcm_from_acq_datetime() -> None:
    # if AcquisitionDate and AcquisitionTime not there, can we rely on AcquisitionDateTime?
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    dt = get_datetime_from_dcm(XA30_enhanced_dcm)
    assert dt == datetime.datetime.strptime(
        XA30_enhanced_dcm.get("AcquisitionDateTime"), "%Y%m%d%H%M%S.%f"
    )


def test_get_datetime_from_dcm_from_only_series_date_time() -> None:
    # if acquisition date/time/datetime not available, can we rely on SeriesDate & SeriesTime?
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    del XA30_enhanced_dcm.AcquisitionDateTime
    dt = get_datetime_from_dcm(XA30_enhanced_dcm)
    assert dt == datetime.datetime.strptime(
        XA30_enhanced_dcm.get("SeriesDate") + XA30_enhanced_dcm.get("SeriesTime"),
        "%Y%m%d%H%M%S.%f",
    )


def test_get_datetime_from_dcm_wo_dt() -> None:
    # if there's no known source (e.g., after anonymization), are we still able to proceed?
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    del XA30_enhanced_dcm.AcquisitionDateTime
    del XA30_enhanced_dcm.SeriesDate
    del XA30_enhanced_dcm.SeriesTime
    assert get_datetime_from_dcm(XA30_enhanced_dcm) is None


@pytest.mark.parametrize("dcmfile", TEST_DICOM_PATHS)
def test_create_seqinfo(
    dcmfile: str,
) -> None:
    mw = wrapper_from_file(dcmfile)
    seqinfo = create_seqinfo(mw, [dcmfile], op.basename(dcmfile))
    assert seqinfo.sequence_name


@pytest.mark.ai_generated
def test_get_datetime_strings_from_dcm_acq_date_time() -> None:
    # AcquisitionDate/AcquisitionTime are taken as is whenever both are present
    typical_dcm = dcm.dcmread(
        op.join(TESTS_DATA_PATH, "phantom.dcm"), stop_before_pixels=True
    )
    assert get_datetime_strings_from_dcm(typical_dcm) == (
        typical_dcm.get("AcquisitionDate"),
        typical_dcm.get("AcquisitionTime"),
    )


@pytest.mark.ai_generated
def test_get_datetime_strings_from_dcm_acq_datetime() -> None:
    # https://github.com/nipy/heudiconv/issues/537 -- some DICOMs (e.g. XA30
    # enhanced ones) have only AcquisitionDateTime, and we should still be able
    # to provide date and time
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    assert "AcquisitionDate" not in XA30_enhanced_dcm
    assert "AcquisitionTime" not in XA30_enhanced_dcm

    date, time = get_datetime_strings_from_dcm(XA30_enhanced_dcm)
    acq_datetime = XA30_enhanced_dcm.get("AcquisitionDateTime")
    assert date == acq_datetime[:8]
    assert date is not None and time is not None
    assert datetime.datetime.strptime(
        date + time, "%Y%m%d%H%M%S.%f"
    ) == datetime.datetime.strptime(acq_datetime, "%Y%m%d%H%M%S.%f")


@pytest.mark.ai_generated
def test_get_datetime_strings_from_dcm_series_date_time() -> None:
    # fall back to SeriesDate/SeriesTime if no acquisition date/time/datetime
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    del XA30_enhanced_dcm.AcquisitionDateTime
    date, time = get_datetime_strings_from_dcm(XA30_enhanced_dcm)
    assert date == XA30_enhanced_dcm.get("SeriesDate")
    assert date is not None and time is not None
    assert datetime.datetime.strptime(
        date + time, "%Y%m%d%H%M%S.%f"
    ) == datetime.datetime.strptime(
        XA30_enhanced_dcm.get("SeriesDate") + XA30_enhanced_dcm.get("SeriesTime"),
        "%Y%m%d%H%M%S.%f",
    )


@pytest.mark.ai_generated
def test_get_datetime_strings_from_dcm_wo_dt() -> None:
    # no date/time information whatsoever (e.g. after anonymization) -- no error
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    del XA30_enhanced_dcm.AcquisitionDateTime
    del XA30_enhanced_dcm.SeriesDate
    del XA30_enhanced_dcm.SeriesTime
    assert get_datetime_strings_from_dcm(XA30_enhanced_dcm) == (None, None)


@pytest.mark.ai_generated
def test_get_datetime_strings_from_dcm_partial() -> None:
    # if only a date is known and nothing else -- return it with time being None
    typical_dcm = dcm.dcmread(
        op.join(TESTS_DATA_PATH, "phantom.dcm"), stop_before_pixels=True
    )
    acq_date = typical_dcm.get("AcquisitionDate")
    del typical_dcm.AcquisitionTime
    del typical_dcm.SeriesDate
    del typical_dcm.SeriesTime
    assert get_datetime_strings_from_dcm(typical_dcm) == (acq_date, None)


@pytest.mark.ai_generated
def test_multi_orientation_seqinfo() -> None:
    # nibabel >= 5.5.0 by default would warn (our pytest configuration turns
    # warnings into errors) and retain only the frames of the first orientation.
    # We want all the frames, and thus the same seqinfo, with any nibabel.
    mw = wrapper_from_file(XA30_ENHANCED_DCM_PATH, force=True, stop_before_pixels=True)
    assert isinstance(mw, dw.MultiframeWrapper)
    assert len(mw.frames) == 3
    assert mw.image_shape == (162, 162, 3)

    # and that is what we get through the code path used while converting
    seqinfos = group_dicoms_into_seqinfos(
        [XA30_ENHANCED_DCM_PATH], "studyUID", flatten=True
    )
    (seqinfo,) = seqinfos
    assert (seqinfo.dim1, seqinfo.dim2, seqinfo.dim3, seqinfo.dim4) == (162, 162, 3, 1)


@pytest.mark.ai_generated
def test_known_nibabel_frame_filters() -> None:
    # wrapper_from_file deliberately does not follow the default frame filters
    # of nibabel.  Fail whenever nibabel gains a default filter we have not
    # considered yet, so we make a conscious decision on either to adopt it in
    # wrapper_from_file (it could change seqinfo) or to list it here.
    default_filters = getattr(
        dw,
        "DEFAULT_FRAME_FILTERS",
        # was misspelled before nibabel 5.5.0
        getattr(dw, "DEFUALT_FRAME_FILTERS", None),
    )
    assert (
        default_filters is not None
    ), "nibabel no longer exposes default frame filters under a known name"
    assert {type(f).__name__ for f in default_filters} <= {
        "FilterMultiStack",
        "FilterDwiIso",
        # added in 5.5.0, intentionally not used by wrapper_from_file
        "FilterMultiOrient",
    }


@pytest.mark.ai_generated
@pytest.mark.parametrize("dcmfile", TEST_DICOM_PATHS)
def test_create_seqinfo_date_time(dcmfile: str) -> None:
    # all our test DICOMs do carry some date/time information, and seqinfo
    # should expose it regardless of which tags it comes from
    mw = wrapper_from_file(dcmfile)
    seqinfo = create_seqinfo(mw, [dcmfile], op.basename(dcmfile))
    assert seqinfo.date is not None
    assert seqinfo.time is not None
    assert datetime.datetime.strptime(
        seqinfo.date + seqinfo.time, "%Y%m%d%H%M%S.%f"
    ) == get_datetime_from_dcm(mw.dcm_data)


@pytest.mark.parametrize("dcmfile", TEST_DICOM_PATHS)
def test_get_reproducible_int(dcmfile: str) -> None:
    assert type(get_reproducible_int([dcmfile])) is int


@pytest.mark.skip(
    reason="This test was mistakenly marked as a fixture, and removing the fixture decorator led to the test failing.  Don't know how to fix."
)
def test_get_reproducible_int_wo_dt(tmp_path: Path) -> None:
    # can this function return an int when we don't have any usable dates?
    typical_dcm = dcm.dcmread(
        op.join(TESTS_DATA_PATH, "phantom.dcm"), stop_before_pixels=True
    )
    del typical_dcm.SeriesDate
    del typical_dcm.AcquisitionDate
    dcm.dcmwrite(tmp_path, typical_dcm)

    assert type(get_reproducible_int([str(tmp_path)])) is int


@pytest.mark.skip(
    reason="This test was mistakenly marked as a fixture, and removing the fixture decorator led to the test failing.  Don't know how to fix."
)
def test_get_reproducible_int_raises_assertion_wo_dt(tmp_path: Path) -> None:
    # if there's no known source (e.g., after anonymization), is AssertionError Raised?
    XA30_enhanced_dcm = dcm.dcmread(
        XA30_ENHANCED_DCM_PATH,
        stop_before_pixels=True,
    )
    del XA30_enhanced_dcm.AcquisitionDateTime
    del XA30_enhanced_dcm.SeriesDate
    del XA30_enhanced_dcm.SeriesTime
    dcm.dcmwrite(tmp_path, XA30_enhanced_dcm)
    with pytest.raises(AssertionError):
        get_reproducible_int([str(tmp_path)])


def _timestamps(offsets: list[float]) -> list[datetime.datetime]:
    start = datetime.datetime(2020, 1, 1, 12)
    return [start + datetime.timedelta(seconds=offset) for offset in offsets]


def _edit_dicom(fn: str, **tags: Any) -> None:
    """Set `tags` in the DICOM `fn`; a tag given as None is removed."""
    dcm_data = dcm.dcmread(fn, stop_before_pixels=True)
    with warnings.catch_warnings():
        # pydicom >= 2.3 warns about an invalid value
        warnings.simplefilter("ignore")
        for tag, value in tags.items():
            if value is not None:
                setattr(dcm_data, tag, value)
            elif tag in dcm_data:
                delattr(dcm_data, tag)
    dcm.dcmwrite(fn, dcm_data)


@pytest.mark.ai_generated
@pytest.mark.parametrize("tz_offset", [None, "+0100"])
def test_get_file_timings_times(tmp_path: Path, tz_offset: str | None) -> None:
    dicom_list = make_timed_dicoms(tmp_path, [2, 0, 4, 7], tz_offset=tz_offset)
    timestamps = [timing.time for timing in get_file_timings(dicom_list)]
    # in dicom_list order, and exactly what a full header read gives -- in
    # particular equally timezone-aware, so the two can be compared
    assert timestamps == [
        get_datetime_from_dcm(dcm.dcmread(f, stop_before_pixels=True))
        for f in dicom_list
    ]
    assert [t.second for t in timestamps] == [2, 0, 4, 7]
    assert all((t.tzinfo is not None) == bool(tz_offset) for t in timestamps)


_NO_DATETIME = dict.fromkeys(
    ["AcquisitionDate", "AcquisitionTime", "AcquisitionDateTime", "SeriesDate"]
    + ["SeriesTime"]
)
_SERIES_TIME_ONLY = dict(
    AcquisitionTime=None, SeriesDate="20200101", SeriesTime="115930.000000"
)


@pytest.mark.ai_generated
@pytest.mark.parametrize(
    "edits,expected_seconds",
    [
        # a file with a malformed, or without any, date/time is skipped
        pytest.param({1: dict(AcquisitionTime="not-a-time")}, [0, 2], id="malformed"),
        pytest.param({1: _NO_DATETIME}, [0, 2], id="no-datetime"),
        pytest.param(dict.fromkeys(range(3), _NO_DATETIME), [], id="no-datetimes"),
        # and so is one with only the (earlier) start time of the series
        # (https://github.com/nipy/heudiconv/issues/878) ...
        pytest.param({2: _SERIES_TIME_ONLY}, [0, 1], id="series-time"),
        pytest.param(
            {
                0: _SERIES_TIME_ONLY,
                1: dict(_NO_DATETIME, AcquisitionDateTime="20200101120005.000000"),
            },
            [5, 2],
            id="series-time-vs-AcquisitionDateTime",
        ),
        # ... unless that is all there is
        pytest.param(
            dict.fromkeys(range(3), _SERIES_TIME_ONLY), [30] * 3, id="series-times"
        ),
    ],
)
def test_get_file_timings_times_of_odd_files(
    tmp_path: Path, edits: dict[int, dict[str, Any]], expected_seconds: list[int]
) -> None:
    dicom_list = make_timed_dicoms(tmp_path, [0, 1, 2])
    for i, tags in edits.items():
        _edit_dicom(dicom_list[i], **tags)
    timestamps = [timing.time for timing in get_file_timings(dicom_list)]
    assert [t.second for t in timestamps] == expected_seconds


@pytest.mark.ai_generated
def test_get_file_timings(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    dicom_list = make_timed_dicoms(tmp_path, [2, 0, 4, 7], numbers=[2, 1, 3, 4])
    _edit_dicom(dicom_list[0], TemporalPositionIdentifier=5)
    # those without a time are left out, with a single warning for them all
    for fn in dicom_list[2:]:
        _edit_dicom(fn, AcquisitionTime="not-a-time")
    assert get_file_timings(dicom_list) == [
        (_timestamps([2])[0], 2, 5),
        (_timestamps([0])[0], 1, None),
    ]
    assert [r.getMessage() for r in caplog.records if r.name == "heudiconv.dicoms"] == [
        "Failed to parse the acquisition datetime of 2 of 4 files, the first "
        f"being {dicom_list[2]}: Unable to parse datetime string: not-a-time"
    ]


@pytest.mark.ai_generated
def test_get_file_timings_times_mixed_timezone_awareness(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # DICOMs of a run do not always agree on carrying TimezoneOffsetFromUTC,
    # and a mix of aware and naive datetimes could not be compared
    dicom_list = make_timed_dicoms(tmp_path, [2, 0, 4, 7], tz_offset="+0100")
    _edit_dicom(dicom_list[1], TimezoneOffsetFromUTC=None)

    timestamps = [timing.time for timing in get_file_timings(dicom_list)]
    assert timestamps == _timestamps([2, 0, 4, 7])
    assert "timezone-naive" in caplog.text

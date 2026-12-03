==========================
Duration of an acquisition
==========================

Upon conversion to BIDS, HeuDiConv records in the ``duration`` column of
``_scans.tsv`` how long, in seconds, the stored data took to acquire: from
the onset of the first stored volume, which is what ``acq_time`` is, to the
end of the last one.  The preparation, reference and dummy scans which
precede the first stored volume are thus not meant to be counted, although
scanners count them in the durations they report.

All that HeuDiConv knows about establishing it is in
:mod:`heudiconv.duration`, so that the module could be replaced as a whole
should ``dcm2niix`` come to provide such a duration (see `Relation to
dcm2niix`_).  Where no source below applies, ``n/a`` is recorded: no
duration is preferred to a wrong one.

What a duration includes depends on what it was established from, which the
``duration_source`` column next to it tells, by the names given below in
parentheses; ``scans.json`` describes them too.

From DICOMs
===========

Upon conversion, and for a dataset converted earlier which has its DICOMs
under ``sourcedata/``, the first of these to apply is used:

1. **GE's private "Acquisition Duration"** (0019,105A) (``ge-tag``).  It is
   of all the volumes planned (``NumberOfTemporalPositions``), so if fewer
   are stored, it is scaled to their share (``ge-tag-scaled``).  The acquisition times in GE files do not
   tell their volumes apart, hence this comes first.
2. **Onsets of the numbered volumes** (``volume-onsets``).  Volumes are numbered by
   ``AcquisitionNumber`` (Siemens) or ``TemporalPositionIdentifier``
   (Philips), if the files have at least two of those, and their volumes
   follow in time as they do in number.  The duration is from the first
   onset to the end of the last volume, a volume taking as long as onsets
   are apart per their numbers.  This and the next one are the only sources
   which leave out what precedes the first stored volume.
3. **RepetitionTime of a single 2D single-shot echo-planar volume**
   (``epi-volume``) of Siemens.  A volume of a 2D (``MRAcquisitionType``)
   echo-planar (``ScanningSequence`` with ``EP``) acquisition which is not
   segmented (``sFastImaging.lSegments`` of the protocol) is acquired
   within a ``RepetitionTime``; 3D ones take a ``RepetitionTime`` per
   segment.  What is derived (``ImageType``) from such an acquisition is
   not one.  It is a single volume if its protocol is of a single one, all
   its files have the same ``AcquisitionNumber``, and their acquisition
   times (of slices) are within a ``RepetitionTime``.  The tag and the
   protocol below would count the dummy scans before it too.
4. **The AcquisitionDuration tag** (0018,9073) (``dicom-tag``), unless shorter than the
   acquisition times of the files span (then it is of a single volume),
   longer than 4 hours, or of UIH, which has it in milliseconds.  Nor if
   the run was planned to have more than one volume
   (``NumberOfTemporalPositions``): its volumes could not be told apart
   above, and the tag is of all of them, whichever are stored; so the 2
   files of a reference volume of a run of 4 in ``dcm_qa_physio`` would get
   its 33.9 s.
5. **The scan time declared in a Siemens protocol** (``lTotalScanTimeSec``)
   (``siemens-protocol``), if the protocol is of a single volume.  That is
   what is left for a volume which takes many ``RepetitionTime`` to acquire
   (e.g. MPRAGE, gradient echo field maps).  It is an upper bound, since it
   includes preparation and dummy scans.

Spectroscopy gets none: its ``AcquisitionDuration`` could be of each file.

With just two volumes which are numbered consecutively, how long a volume
takes cannot be told from how far apart they are, since what precedes the
second one (e.g. multiband reference scans) may be in between.  They get
two ``RepetitionTime`` if they are one apart, and ``n/a`` otherwise.

From a NIfTI and its sidecar
============================

Only if a scan has no (readable) DICOMs under ``sourcedata/``,
``--command populate-scans-duration`` goes by the converted files: for more
than one volume it is their number times ``RepetitionTime``
(``tr-x-volumes``), and for a single one the ``AcquisitionDuration`` of the
sidecar (``sidecar-tag``), if not over 4 hours.
Volumes which are not a ``RepetitionTime`` apart get ``n/a``: anything with
``VolumeTiming``, and ASL and spectroscopy, which are told by their BIDS
suffix (``asl``, ``m0scan``, ``svs``, ``mrsi``, ``unloc``, ``mrsref``) or, for
ASL, ``ArterialSpinLabelingType`` in the sidecar -- which ``dcm2niix`` records
for Siemens only.  A NIfTI which cannot be read, e.g. annexed and not
present, is an error, as are DICOMs which are there but cannot be read: the
sidecar is no substitute for them.

What the rules are based on
===========================

They were arrived at, and are checked, on the 404 series (36,768 DICOMs) of
39 of the ``dcm_qa*`` collections at https://github.com/neurolabusc (see `Li et
al., 2025 <https://doi.org/10.1038/s41597-025-05503-w>`_).  What
:mod:`heudiconv.duration` goes by for each of those series, and what it
gives, is recorded in ``heudiconv/tests/data/dcm_qa_durations.json``, which
the tests go through; with ``HEUDICONV_TEST_DCM_QA`` pointing to clones of
the collections, they also check that record against the DICOMs themselves.
The durations in it are what the code gave; what is independent of the code
is the number of volumes and the ``RepetitionTime`` which ``dcm2niix`` made
of a series, recorded along where it made a single 4D image of it.
267 series get a duration: 103 from the onsets of their volumes, 77 from
GE's tag (27 of them scaled), 40 from ``AcquisitionDuration``, 31 from the
``RepetitionTime`` of a single echo-planar volume, and 16 from a Siemens
protocol.

**The tag counts more than what is stored.**  For complete Siemens XA runs it
exceeds what the onsets of their volumes span by an amount which depends on
the acceleration, the multiband factor and the sequence, and which no
standard attribute records:

==============================================  ==================
Run                                             Excess, in TRs
==============================================  ==================
ASL (``dcm_qa_xa30``)                           0.4
BOLD, GRAPPA 2 and 3 (``dcm_qa_xa60``)          5 and 7
BOLD (``dcm_qa_xa30``, ``dcm_qa_noRF``)         8 to 10
Diffusion (``dcm_qa_xa30``, ``dcm_qa_xa60``)    3 to 15
CMRR multiband 2 and 5 (``dcm_qa_xa60``)        12 to 16, 24 to 33
==============================================  ==================

E.g. for the 20 volumes of ``func-bold_task-fa_run-1`` of ``dcm_qa_xa30``,
1 s apart, the tag is of 27.89 s.

**The tag is of what was planned.**  For a run which got aborted, as
``xa_4d_interrupted`` among the test data of HeuDiConv, it is of the full
protocol (602.7 s), whereas the 2 stored volumes, numbered 1 and 21, are
36.2 s apart: 38.0 s.

**The tag may be of a single volume**, as for 3D EPI and ASL of Siemens XA60:
about 1 s for runs of 12 to 24 s (``dcm_qa_ep3d``), and 12.8 s for one of
395 s (``dcm_qa_asl``).

**Acquisition times alone do not tell volumes.**  Files of two echoes of a
field map may be a ``RepetitionTime`` apart (``dcm_qa_xa30``: 0.6025 s, for
a scan of 76.2 s), files of the echoes of a volume milliseconds apart
(``dcm_qa_me``, ``dcm_qa_physio``), and files of slices anywhere within a
``RepetitionTime``.  ``AcquisitionNumber`` is the same for all of those.  Of
the 103 series which get their duration from the onsets of their volumes (99
of Siemens, 4 of Philips), ``dcm2niix`` makes a single 4D image of 95.  For
the 84 of them which are not ASL, the duration is within 2% of the number
of its volumes times its ``RepetitionTime``; for ASL that is no measure,
volumes taking several ``RepetitionTime`` each.

**GE's times are, as a rule, not of volumes.**  In 76 of the 77 GE series
they are the same for all files, or change just as a second passes, also
where the files do carry a ``TemporalPositionIdentifier``; hence the
requirement for volumes to follow in time as they do in number, which the
Siemens and Philips series above meet, and of GE's only the one with a
variable delay between volumes (``dcm_qa_ge``).  GE's tag is right where
``RepetitionTime`` times volumes is not, going by the trigger times: for
the runs with a delay between volumes (``dcm_qa_ge``: 13.15 s and 19 s for
10 volumes with a ``RepetitionTime`` of 1 s), and those of ``dcm_qa_trt``
(40 s for 10 volumes, 4 s apart, with a ``RepetitionTime`` of 2 s).

Known limitations
=================

- From GE's tag, the ``AcquisitionDuration`` tag and a Siemens protocol the
  duration includes what preceded the first stored volume; e.g. 6.6 s for 3
  stored volumes 2 s apart of ``dcm_qa_ge``.  The latter two are moreover
  of what was planned.  How GE's tag is for a run aborted on the scanner
  was not checked.
- A single echo-planar volume is taken to last one ``RepetitionTime``.
  That is too short if it was acquired in more than one, which the header
  does not always tell (readout-segmented diffusion, averages): the M0 of
  ``pcasl_2d_m0`` of ``dcm_qa_asl`` gets 2 s, its protocol declaring 16 s,
  and whether those 8 ``RepetitionTime`` are of dummy scans was not
  established.
- Times of the frames of a multi-frame (enhanced) file are not looked at,
  so a run stored in a single such file gets its tag: 16.4 s for the 4
  volumes 1.5 s apart of the Philips ``resting_state`` of ``dcm_qa_enh``,
  and 150 s for the 130 s of Canon's diffusion in ``dcm_qa_canon_enh``.
- Two volumes numbered consecutively, but not a ``RepetitionTime`` apart,
  get ``n/a`` even where their distance is how long each took (ASL,
  ``pasl_3d_m0`` of ``dcm_qa_asl``).
- From a NIfTI and its sidecar, the number of volumes times
  ``RepetitionTime`` leaves out any delay between volumes, and
  ``AcquisitionDuration`` is as ``dcm2niix`` passed it on.  A dataset with
  DICOMs kept for some scans only thus has durations of two kinds, told
  apart by ``duration_source``.
- Where conversion goes by a tag, converting and filling in later without
  DICOMs give different durations: 150 s against 130 s for Canon's diffusion,
  40 s against 20 s for ``dcm_qa_trt``.
- Not represented in those collections, hence not checked: runs aborted on
  the scanner other than ``xa_4d_interrupted``; long runs (4 series have 50
  or more numbered volumes, none over 102); sparse, clustered or triggered acquisitions; PET; Bruker
  and other vendors.  The 26 CT series, Canon's and UIH's classic files get
  ``n/a``.

Relation to dcm2niix
====================

``dcm2niix`` passes the ``AcquisitionDuration`` tag (GE's private one taking
precedence) on to the JSON sidecar as is, whatever it is of (`#606
<https://github.com/rordenlab/dcm2niix/issues/606>`_, `#808
<https://github.com/rordenlab/dcm2niix/issues/808>`_), and uses the times of
volumes only to establish ``RepetitionTime``.  That such tags count dummy
scans, whose number is not recorded, was noted for Philips in `#369
<https://github.com/rordenlab/dcm2niix/issues/369>`_; a request for
``FrameAcquisitionDuration`` (`#991
<https://github.com/rordenlab/dcm2niix/issues/991>`_) was declined for BIDS
not defining such timing for it to follow.  The start of an acquisition was
taken up in `#1039 <https://github.com/rordenlab/dcm2niix/issues/1039>`_.
Should ``dcm2niix`` report the duration of the stored data, e.g. upon BIDS
defining it (`bids-specification#2508
<https://github.com/bids-standard/bids-specification/pull/2508>`_),
:func:`heudiconv.duration.from_sidecar` would read it, and the rest of the
module could go.

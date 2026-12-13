=============
CLI Reference
=============

``heudiconv`` processes DICOM files and converts the output into user defined
paths.

Working with commands
---------------------

``--command`` selects an operation instead of DICOM conversion. Commands do not
need ``-c dcm2niix``. The meaning of the input path depends on the command:

.. list-table::
   :header-rows: 1
   :widths: 25 35 40

   * - Command
     - Input
     - Operation
   * - ``heuristics``
     - None
     - List built-in heuristics and their descriptions.
   * - ``heuristic-info``
     - ``-f`` heuristic name or file
     - Print the heuristic's full description.
   * - ``ls``
     - ``--files`` DICOM files, directories, or archives; ``-f`` required
     - List study sessions and sequence counts using the heuristic and grouping.
   * - ``populate-templates``
     - ``--files`` BIDS dataset roots; ``-f`` required
     - Create missing dataset templates and aggregate task metadata.
   * - ``populate-intended-for``
     - ``-o`` BIDS dataset root; optional ``-s``, ``-ss``, and ``-f``
     - Match fieldmaps to existing images and update their ``IntendedFor`` fields.
   * - ``sanitize-jsons``
     - ``--files`` BIDS JSON sidecars
     - Remove acquisition/study/series dates, record the HeuDiConv version, and
       fill fieldmap echo times when the matching magnitude sidecars are present.
   * - ``treat-jsons``
     - ``--files`` metadata JSON files
     - Apply HeuDiConv's metadata cleanup and formatting to those files.

Discover and inspect heuristics::

    heudiconv --command heuristics
    heudiconv --command heuristic-info -f reproin
    heudiconv --command ls -f reproin --files /path/to/dicoms

To populate templates in an existing BIDS dataset, pass its root with
``--files``. ``-o`` does not select the dataset for this command::

    heudiconv --command populate-templates -f reproin --files /path/to/bids

The heuristic's optional ``DEFAULT_FIELDS`` supplies template defaults. Review
the generated placeholders in ``dataset_description.json``, ``README``, and
``CHANGES``. Existing template files are preserved; aggregated ``task-*.json``
files may be regenerated, and missing event templates may be created.

To recompute fieldmap assignments for one subject and session::

    heudiconv --command populate-intended-for -o /path/to/bids -s 01 -ss baseline -f heuristic.py

Subject and session arguments are labels without ``sub-`` and ``ses-``. Omitting
``-s`` processes subjects found under the dataset; omitting ``-ss`` processes
their sessions, or the subject directory for sessionless data. The optional
heuristic's ``POPULATE_INTENDED_FOR_OPTS`` controls matching, as described in
:doc:`heuristics`.

The JSON commands edit the explicitly supplied files in place::

    heudiconv --command sanitize-jsons --files /path/to/bids/sub-01/anat/sub-01_T1w.json
    heudiconv --command treat-jsons --files /path/to/metadata.json

``sanitize-jsons`` is intended for conversion sidecars, not every JSON file in a
dataset. It is separate from the broader metadata normalization in
``treat-jsons``.

All options
-----------

.. argparse::
   :ref: heudiconv.cli.run.get_parser
   :prog: heudiconv
   :nodefault:
   :nodefaultconst:

Scan durations in ``_scans.tsv``
================================

Upon conversion to BIDS, the ``duration`` column of each ``_scans.tsv`` gets
the :doc:`duration of the stored data <duration>` in seconds,
``duration_source`` what it was established from, and ``acq_time`` the time
of the earliest DICOM.  To add ``duration`` to a dataset converted
before that, run::

    heudiconv --command populate-scans-duration --files /path/to/bids

It is taken from the DICOMs kept under ``sourcedata/`` or, without those,
estimated from the NIfTI and its JSON sidecar; ``n/a`` is recorded where
neither tells.  The content of those files has to be present: in a DataLad
dataset, ``datalad get`` them first (``sourcedata`` too), or name them as
``--input`` of ``datalad run``.  A scan whose DICOMs are there but cannot be
read, or which has none and whose NIfTI cannot be read, is an error: the
other scans get done, and the command fails in the end.  So it does for a
path with no ``*_scans.tsv`` under it, after doing the other paths.  A
scan listed as ``.nii.gz`` whose NIfTI is not compressed (``.nii``) is
taken as such.  Rows which already have a duration are left alone unless
``--overwrite`` is given, and even then keep a value which could not be
re-established.

If ``acq_time`` of a row whose duration gets filled in is not the time of
the earliest DICOM under ``sourcedata/`` (see `issue 876
<https://github.com/nipy/heudiconv/issues/876>`_), or not the
``AcquisitionTime`` of its JSON sidecar, that is reported.  With
``--fix-acq-time`` that is checked for every row, and corrected, along with
``AcquisitionTime`` in the scan's own JSON sidecar.  A difference of more than 12 hours is taken for
shifted (anonymized) dates and left alone, and so is an ``acq_time`` with a
timezone where the DICOMs tell none.  The command also adds the
description of ``duration`` to ``scans.json``.

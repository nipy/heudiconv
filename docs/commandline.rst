=============
CLI Reference
=============

``heudiconv`` processes DICOM files and converts the output into user defined
paths.

To inspect inputs before choosing a conversion heuristic, use::

    heudiconv --command ls --files /path/to/dicoms

Without ``-f``, this lists the DICOM study identifiers and sequence counts for
each input path. No subject identifier is required and no conversion output is
created. Directories and supported archives are expanded as for conversion;
``--grouping`` controls the grouping (``custom`` still requires a heuristic).
Supply ``-f`` to use a heuristic's subject/session identification, filters and
optional ``ls`` display hook instead.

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

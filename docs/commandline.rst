=============
CLI Reference
=============

``heudiconv`` processes DICOM files and converts the output into user defined
paths.

Large DICOM collections
=======================

Pass a directory to ``--files`` instead of expanding every DICOM filename in
the shell. HeuDiConv searches that directory recursively. For example, preview
one subject's conversion assignments without converting images:

.. code-block:: console

   heudiconv --files "/data/dicom/01" -s 01 -f heuristic.py -o /data/bids -b -c none

Replace the paths and heuristic with your own. Choose a directory containing
the intended subject's data when supplying ``-s`` explicitly.

For a subject-based input layout, a quoted ``-d`` template lets HeuDiConv expand
the pattern after the process has started:

.. code-block:: console

   heudiconv -d "/data/dicom/{subject}/*.dcm" -s 01 -f heuristic.py -o /data/bids -b -c none

Keep the quotes around the whole template. An unquoted ``*.dcm`` can expand to
tens of thousands of shell arguments and trigger ``Argument list too long``
before HeuDiConv starts. Quoting a wildcard passed to ``--files`` is not a
substitute: use a directory with ``--files``, or a pattern with ``-d``.

These forms avoid the shell's argument limit; they do not reduce the amount of
DICOM data HeuDiConv must inspect. Keep the files belonging to each series
together. Once the preview is correct, use ``-c dcm2niix`` for conversion.

Command-line options
====================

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

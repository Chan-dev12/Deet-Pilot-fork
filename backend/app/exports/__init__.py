"""Excel / PDF export writers. Owner: build agent A4.

Functions (all return bytes): mds_xlsx, mds_pdf, compliance_xlsx, registers_xlsx (clarifications +
deviation register sheets), tbe_xlsx, tbe_pdf. Inputs are the DTOs in app.exports.types.
"""

from app.exports.compliance import compliance_xlsx, registers_xlsx
from app.exports.mds import mds_pdf, mds_xlsx
from app.exports.tbe import tbe_pdf, tbe_xlsx

__all__ = ["compliance_xlsx", "mds_pdf", "mds_xlsx", "registers_xlsx", "tbe_pdf", "tbe_xlsx"]

from frappe.model.document import Document


class CommerceParcel(Document):
    """One parcel of one shop, read from its courier. Never booked or changed from here."""

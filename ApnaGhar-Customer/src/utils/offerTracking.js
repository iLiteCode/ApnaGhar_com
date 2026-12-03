import axios from "axios";

// Privacy-conscious offer analytics: a random id kept in this browser, no personal data beyond the signed-in account id.
export const visitorId = () => {
  try {
    let id = localStorage.getItem("offer_visitor");
    if (!id) {
      id = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
      localStorage.setItem("offer_visitor", id);
    }
    return id;
  } catch (e) {
    return "";
  }
};

export const trackOffers = (type, offerIds) => {
  if (!offerIds.length) return;
  axios
    .post(`${process.env.REACT_APP_API_URL}/cust_api/offer_event`, {
      type,
      offer_ids: offerIds,
      visitor_id: visitorId(),
      user_id: sessionStorage.getItem("accessToken") || "",
    })
    .catch(() => {}); // analytics must never get in the visitor's way
};

// Where a click on an offer card leads: promotions go to the plans page, property offers to their detail page as before.
export const offerTargetOf = (offer) =>
  offer?.is_promotion
    ? { pathname: "/dashboard", state: { page: "mySubscriptions" } }
    : { pathname: `/offerdetail/${offer?.property_id || "#"}`, state: { offer } };

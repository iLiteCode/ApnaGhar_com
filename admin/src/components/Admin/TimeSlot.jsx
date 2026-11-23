import React, { useState, useEffect } from "react";
import axios from "axios";
import "bootstrap/dist/css/bootstrap.min.css";
import { FaPlus, FaTrash, FaCheck, FaTimes } from "react-icons/fa";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faClock } from "@fortawesome/free-solid-svg-icons";

const TimeSlot = () => {
  const [fetchedTimeSlots, setFetchedTimeSlots] = useState([]);
  const [fromTime, setFromTime] = useState("");
  const [toTime, setToTime] = useState("");
  const [fetchLoading, setFetchLoading] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [deleteConfirmationId, setDeleteConfirmationId] = useState(null);

  useEffect(() => {
    fetchTimeSlots();
  }, []);

  const fetchTimeSlots = async () => {
    setFetchLoading(true);
    setError(null);

    try {
      const response = await axios.post(
        `${process.env.REACT_APP_API_BASE_URL}/cust_api/get_timeslot`,
        { user_id: "6717701e821a4461403531d8" }
      );

      if (response.status === 200) {
        const fetchedData = response.data.data;
        if (fetchedData.length > 0) {
          setFetchedTimeSlots(fetchedData);
        } else {
          setFetchedTimeSlots([]);
          setError("No timeslots found.");
        }
      } else {
        setError("Failed to fetch timeslots. Please try again.");
        setFetchedTimeSlots([]);
      }
    } catch (err) {
      console.error("API Error:", err);
      setError("An error occurred while fetching the timeslots.");
      setFetchedTimeSlots([]);
    } finally {
      setFetchLoading(false);
    }
  };

  // Helper function to format time
  const formatTimeTo12Hour = (time) => {
    const [hours, minutes] = time.split(":").map(Number);
    const period = hours >= 12 ? "PM" : "AM";
    const formattedHours = hours % 12 || 12; // Convert to 12-hour format
    return `${formattedHours.toString().padStart(2, "0")}:${minutes
      .toString()
      .padStart(2, "0")} ${period}`;
  };

  const handleAddTimeSlot = async (e) => {
    e.preventDefault();
    setError(null);
    setSuccess(null);

    if (!fromTime || !toTime) {
      setError("Please select both 'From Time' and 'To Time'.");
      return;
    }

    // Format the times to "02:00 PM - 03:00 PM"
    const formattedFromTime = formatTimeTo12Hour(fromTime);
    const formattedToTime = formatTimeTo12Hour(toTime);
    const timeslot = `${formattedFromTime} - ${formattedToTime}`;

    try {
      const response = await axios.post(
        `${process.env.REACT_APP_API_BASE_URL}/cust_api/add_timeslot`,
        {
          user_id: "6717701e821a4461403531d8",
          timeslot,
        }
      );

      if (response.status === 200 || response.status === 201) {
        setSuccess("Timeslot added successfully!");
        setFromTime("");
        setToTime("");
        fetchTimeSlots();
        setTimeout(() => setSuccess(null), 3000);
      } else {
        setError("Failed to add timeslot. Please try again.");
        setTimeout(() => setError(null), 3000);
      }
    } catch (err) {
      console.error("API Error:", err);
      setError("An error occurred while adding the timeslot.");
      setTimeout(() => setError(null), 3000);
    }
  };


  const handleDeleteTimeSlot = async () => {
    if (!deleteConfirmationId) return;

    setError(null);
    setSuccess(null);

    try {
      const response = await axios.delete(
        `${process.env.REACT_APP_API_BASE_URL}/cust_api/delete_timeslot`,
        {
          data: { timeslot_id: deleteConfirmationId },
        }
      );

      if (response.status === 200) {
        setSuccess("Timeslot deleted successfully!");
        fetchTimeSlots();
        setTimeout(() => setSuccess(null), 3000);
      } else {
        setError("Failed to delete timeslot. Please try again.");
        setTimeout(() => setError(null), 3000);
      }
    } catch (err) {
      console.error("API Error:", err);
      setError("An error occurred while deleting the timeslot.");
      setTimeout(() => setError(null), 3000);
    } finally {
      setDeleteConfirmationId(null);
    }
  };

  const confirmDelete = (timeslotId) => {
    setDeleteConfirmationId(timeslotId);
  };

  const cancelDelete = () => {
    setDeleteConfirmationId(null);
  };

  return (
    <div className="container-fluid mt-28 w-100">
      {error && <div className="alert alert-danger">{error}</div>}
      {success && <div className="alert alert-success">{success}</div>}

      <div className="p-2 bg-white border rounded shadow-lg">
        <h4 className="p-2 m-2 text-center bg-white border rounded shadow-sm">
          <FontAwesomeIcon icon={faClock} className="me-2" /> Timeslot Settings
        </h4>

        <div className="card shadow-lg mb-4">
          <div className="card-body">
            <button
              className="btn btn-primary d-flex align-items-center gap-2 float-end"
              data-bs-toggle="offcanvas"
              data-bs-target="#addTimeSlotOffcanvas"
            >
              <FaPlus /> Add Timeslot
            </button>

            {/* Offcanvas Sidebar */}
            <div
              className="mt-28 offcanvas offcanvas-end custom-offcanvas rounded"
              id="addTimeSlotOffcanvas"
              // style={{ width: "40%" }}
            >
              <div className="offcanvas-header custom-offcanvas-header">
                <FaPlus className="me-2" />
                <h5 className="offcanvas-title">Add Timeslot</h5>
                <button
                  type="button"
                  className="btn-close"
                  data-bs-dismiss="offcanvas"
                  aria-label="Close"
                ></button>
              </div>
              <div className="offcanvas-body">
                <form onSubmit={handleAddTimeSlot}>
                  <div className="mb-4">
                    <label htmlFor="fromTime" className="form-label">
                      From Time
                    </label>
                    <input
                      type="time"
                      id="fromTime"
                      value={fromTime}
                      onChange={(e) => setFromTime(e.target.value)}
                      className="form-control"
                      required
                    />
                  </div>
                  <div className="mb-4">
                    <label htmlFor="toTime" className="form-label">
                      To Time
                    </label>
                    <input
                      type="time"
                      id="toTime"
                      value={toTime}
                      onChange={(e) => setToTime(e.target.value)}
                      className="form-control"
                      required
                    />
                  </div>
                  <button type="submit" className="btn btn-primary">
                    Submit
                  </button>
                </form>
              </div>
            </div>

            {/* Displaying Timeslots */}
            {fetchLoading ? (
              <div className="alert alert-info mt-3">Loading...</div>
            ) : (
              <ul className="list-group mt-5">
                {fetchedTimeSlots.map((slot) => (
                  <li
                    key={slot._id}
                    className="list-group-item d-flex justify-content-between shadow-md mb-5 align-items-center p-3"
                  >
                    <span>{slot.timeslot}</span>
                    {deleteConfirmationId === slot._id ? (
                      <div className="d-flex gap-2">
                        <button
                          className="btn btn-danger btn-sm d-flex me-2"
                          onClick={handleDeleteTimeSlot}
                        >
                          <FaCheck className="me-2"/> Confirm
                        </button>
                        <button
                          className="btn btn-secondary btn-sm d-flex"
                          onClick={cancelDelete}
                        >
                          <FaTimes className="me-2"/> Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        className="btn btn-danger btn-sm"
                        onClick={() => confirmDelete(slot._id)}
                      >
                        <FaTrash />
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default TimeSlot;

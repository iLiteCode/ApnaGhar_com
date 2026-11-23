import React, { useState, useEffect, useRef } from "react";
import axios from "axios";
import ProjectCard from "./ProjectCard";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { faPlus, faWarehouse } from "@fortawesome/free-solid-svg-icons";
import { useNavigate } from "react-router-dom";
import { IoIosSearch ,IoMdClose} from "react-icons/io";

const Projects = () => {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccessMessage] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [isFetching, setIsFetching] = useState(false);
  const [searchKeyword, setSearchKeyword] = useState("");
  const [city, setCity] = useState("");
  const [locality, setLocality] = useState("");
  const [projectType, setProjectType] = useState("");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [furnishType, setFurnishType] = useState([]);
  const [bhkType, setBhkType] = useState([]);
  const [sortBy, setSortBy] = useState("");
  const [showFurnishDropdown, setShowFurnishDropdown] = useState(false);
  const [showBhkDropdown, setShowBhkDropdown] = useState(false);
  const navigate = useNavigate();
  const observerRef = useRef(null);
  const loadMoreRef = useRef(null);
  const firstLoad = useRef(true);
  const useFilterApi = useRef(false);
  const userId = sessionStorage.getItem("accessToken") || "67f0ff69d7908f15767d3e64";
  const [priceError, setPriceError] = useState("");

  const priceOptions = [
    { label: "₹ 5 Lakhs", value: 500000 },
    { label: "₹ 10 Lakhs", value: 1000000 },
    { label: "₹ 15 Lakhs", value: 1500000 },
    { label: "₹ 20 Lakhs", value: 2000000 },
    { label: "₹ 25 Lakhs", value: 2500000 },
    { label: "₹ 30 Lakhs", value: 3000000 },
    { label: "₹ 40 Lakhs", value: 4000000 },
    { label: "₹ 50 Lakhs", value: 5000000 },
    { label: "₹ 60 Lakhs", value: 6000000 },
    { label: "₹ 75 Lakhs", value: 7500000 },
    { label: "₹ 90 Lakhs", value: 9000000 },
    { label: "₹ 1 Crore", value: 10000000 },
    { label: "₹ 1.25 Crore", value: 12500000 },
    { label: "₹ 1.5 Crore", value: 15000000 },
    { label: "₹ 1.75 Crore", value: 17500000 },
    { label: "₹ 2 Crore", value: 20000000 },
    { label: "₹ 3 Crore", value: 30000000 },
    { label: "₹ 4 Crore", value: 40000000 },
    { label: "₹ 5 Crore", value: 50000000 },
    { label: "₹ 10 Crore", value: 100000000 },
    { label: "₹ 20 Crore", value: 200000000 },
    { label: "₹ 30 Crore", value: 300000000 },
    { label: "₹ 50 Crore", value: 500000000 },
    { label: "₹ 75 Crore", value: 750000000 },
  ];

  useEffect(() => {
    // Retrieve and clear success message from localStorage
    const message = localStorage.getItem("success");
    if (message) {
      setSuccessMessage(message);
      setTimeout(() => setSuccessMessage(""), 2000);
      localStorage.removeItem("success");
    }
  }, []);

  useEffect(() => {
    // Determine if filters or search are active
    const hasFiltersOrSearch = searchKeyword || city || locality || projectType || minPrice || maxPrice || furnishType.length > 0 || bhkType.length > 0 || sortBy;

    // On first load or when all filters/search are cleared, use get-listing-projects
    if (firstLoad.current || !hasFiltersOrSearch) {
      useFilterApi.current = false;
      setProjects([]);
      setCurrentPage(1);
      fetchProjects(1, true); // true for get-listing-projects
      firstLoad.current = false;
    } else {
      // Use my_project_search_filter when filters or search are active
      useFilterApi.current = true;
      setProjects([]);
      setCurrentPage(1);
      fetchProjects(1, false); // false for my_project_search_filter
    }
  }, [city, locality, projectType, minPrice, maxPrice, searchKeyword, furnishType, bhkType, sortBy]);

  useEffect(() => {
    // Set up Intersection Observer for lazy loading
    if (observerRef.current) observerRef.current.disconnect();

    observerRef.current = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && !isFetching && currentPage < totalPages) {
          fetchProjects(currentPage + 1, !useFilterApi.current);
        }
      },
      { threshold: 0.1 }
    );

    if (loadMoreRef.current) {
      observerRef.current.observe(loadMoreRef.current);
    }

    return () => {
      if (observerRef.current) observerRef.current.disconnect();
    };
  }, [currentPage, totalPages, isFetching]);

  const fetchProjects = async (page, useGetListing = false) => {
    setIsFetching(true);
    setError("");
    try {
      const formData = new FormData();
      formData.append("page", page.toString());
      formData.append("page_size", "8");

      // Use my_project_search_filter only if filters or search are active
      let endpoint = `${process.env.REACT_APP_API_BASE_URL}/cust_api/get_project_list_admin`;
      if (!useGetListing) {
        if (searchKeyword) formData.append("search_keyword", searchKeyword);
        if (city) formData.append("city_name", city);
        if (locality) formData.append("address", locality);
        if (projectType) formData.append("project_type", projectType);
        if (minPrice) formData.append("min_price", minPrice);
        if (maxPrice) formData.append("max_price", maxPrice);
        if (furnishType.length > 0) formData.append("furnish_type", furnishType.join("|"));
        if (bhkType.length > 0) formData.append("bhk_type", bhkType.join("|"));
        if (sortBy) formData.append("sort_by", sortBy);
        endpoint = `${process.env.REACT_APP_API_BASE_URL}/cust_api/my_project_search_filter_admin`;
      }

      const response = await axios.post(endpoint, formData);
      console.log("API Response:", response.data); // Debug log to inspect response

      if (response.data.status === 1) {
        const transformed = response.data.data.map((item) => ({
          _id: item._id,
          project_name: item.project_name,
          address: item.address,
          address_area: item.address_area,
          created_at: item.created_at,
          cover_image: item.cover_image
            ? item.cover_image.startsWith("http")
              ? item.cover_image
              : `${process.env.REACT_APP_API_BASE_URL}/${item.cover_image}`
            : "https://via.placeholder.com/150",
          logo: item.logo
            ? item.logo.startsWith("http")
              ? item.logo
              : `${process.env.REACT_APP_API_BASE_URL}/${item.logo}`
            : "https://via.placeholder.com/55",
          admin_approval: item.admin_approval,
          congfigurations: item.congfigurations || "BHK Not Mentioned",
          view_count: item.view_count,
          leads_count: item.leads_count,
          project_description: item.project_description,
          average_project_price: item.average_project_price,
          project_properties: item.project_properties,
        }));

        setTotalPages(response.data.total_pages || 1);
        setCurrentPage(response.data.current_page);
        setProjects((prevProjects) => [
          ...prevProjects,
          ...transformed
        ]);
      } else {
        setProjects([]);
        setTotalPages(1);
        setError(response.data.msg || "No projects found.");
      }
    } catch (error) {
      console.error("There was an error fetching the projects!", error);
      setError("There was an error fetching the projects");
    } finally {
      setLoading(false);
      setIsFetching(false);
    }
  };

  const handleSearch = () => {
    setProjects([]);
    setCurrentPage(1);
    useFilterApi.current = true;
    fetchProjects(1, false); // Use my_project_search_filter for search
  };

  const handleDelete = async (projectId) => {
    try {
      const response = await axios.delete(
        `${process.env.REACT_APP_API_BASE_URL}/cust_api/delete_project`,
        {
          data: {
            project_id: projectId,
          },
        }
      );

      if (response.data.status === 1) {
        setProjects(projects.filter((project) => project._id !== projectId));
        setSuccessMessage("Project deleted successfully.");
        setTimeout(() => setSuccessMessage(""), 2000);
      } else {
        setError("Error deleting project");
      }
    } catch (error) {
      console.error("Error deleting project", error);
      setError("Error deleting project");
    }
  };

  const handleFurnishTypeChange = (value) => {
    setFurnishType((prev) =>
      prev.includes(value) ? prev.filter((item) => item !== value) : [...prev, value]
    );
  };

  const handleBhkTypeChange = (value) => {
    setBhkType((prev) =>
      prev.includes(value) ? prev.filter((item) => item !== value) : [...prev, value]
    );
  };

  const toggleFurnishDropdown = () => {
    setShowFurnishDropdown((prev) => !prev);
    setShowBhkDropdown(false); // Close other dropdown
  };

  const toggleBhkDropdown = () => {
    setShowBhkDropdown((prev) => !prev);
    setShowFurnishDropdown(false); // Close other dropdown
  };

  // Close dropdowns when clicking outside
  const furnishDropdownRef = useRef(null);
  const bhkDropdownRef = useRef(null);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (furnishDropdownRef.current && !furnishDropdownRef.current.contains(event.target)) {
        setShowFurnishDropdown(false);
      }
      if (bhkDropdownRef.current && !bhkDropdownRef.current.contains(event.target)) {
        setShowBhkDropdown(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);


    const handleMinChange = (e) => {
    const value = e.target.value;
    setMinPrice(value);

    if (maxPrice && Number(value) > Number(maxPrice)) {
      setPriceError("Min price should not be greater than Max price");
    } else {
      setPriceError("");
    }
  };

  const handleMaxChange = (e) => {
    const value = e.target.value;
    setMaxPrice(value);

    if (minPrice && Number(value) < Number(minPrice)) {
      setPriceError("Max price should not be less than Min price");
    } else {
      setPriceError("");
    }
  };

  return (
    <div className="w-100 container-fluid mt-28">
      {error && <div className="alert alert-danger">{error}</div>}
      {success && <div className="alert alert-success">{success}</div>}
      {loading && <div className="alert alert-secondary">Loading...</div>}

      <div className="w-full ">
        <div className="flex items-center justify-between ">
          <hr className="w-1/4 border-t-2 border-black" />
          <div className="flex items-center space-x-4">
            <FontAwesomeIcon icon={faWarehouse} className="mb-3 text-black-500 fa-2x" />
            <p className="text-3xl font-bold text-black">My Projects</p>
          </div>
          <hr className="w-1/4 border-t-2 border-black" />
        </div>

        <div className="p-3">
          <div className="flex flex-col justify-between mb-4 md:flex-row md:items-center">
            <div className="relative md:mt-0">
            <IoIosSearch
              className="absolute text-gray-500 transform -translate-y-1/2 cursor-pointer left-3 top-1/2"
              onClick={handleSearch}
            />

            <input
              type="text"
              placeholder="Search"
              value={searchKeyword}
              onChange={(e) => setSearchKeyword(e.target.value)}
              className="px-10 py-2 pr-10 border rounded-lg outline-none w-72 focus:ring-2 focus:ring-purple-400"
            />

            {searchKeyword && (
              <button
                onClick={() => setSearchKeyword("")}
                className="absolute text-lg text-gray-500 transform -translate-y-1/2 right-3 top-1/2 hover:text-gray-900"
              >
                <IoMdClose />
              </button>
            )}
          </div>
            <div className="flex gap-4 mt-4 md:mt-0">
              <button
                onClick={() => navigate("/amenities")}
                className="px-4 py-2 font-bold text-white bg-blue-500 rounded hover:bg-blue-700 focus:outline-none focus:shadow-outline"
              >
                Amenities
              </button>
              <button
                onClick={() => navigate("/add-project")}
                className="px-4 py-2 font-bold text-white bg-blue-500 rounded hover:bg-blue-700 focus:outline-none focus:shadow-outline"
              >
                <FontAwesomeIcon icon={faPlus} /> Add Project
              </button>
            </div>
          </div>

          {/* filters */}
          <div className="flex flex-wrap justify-start gap-4 mt-6">
            {/* Left Side Fields */}
            <div className="flex gap-4">
              <select
                className="w-24 px-4 py-2 border rounded-lg outline-none md:w-40"
                value={city}
                onChange={(e) => setCity(e.target.value)}
              >
                <option value="">City</option>
                <option value="Nashik">Nashik</option>
                <option value="Mumbai">Mumbai</option>
                <option value="Pune">Pune</option>
                <option value="Delhi">Delhi</option>
                <option value="Bangalore">Bangalore</option>
                <option value="Chennai">Chennai</option>
                <option value="Hyderabad">Hyderabad</option>
                <option value="Kolkata">Kolkata</option>
                <option value="Ahmedabad">Ahmedabad</option>
              </select>
              {/* <div className="relative md:mt-0">
              <input
                type="text"
                placeholder="Enter locality or projects"
                value={locality}
                onChange={(e) => setLocality(e.target.value)}
                className="w-56 px-4 py-2 pr-10 border rounded-lg outline-none md:w-64"
              />

              {locality && (
                <button
                  onClick={() => setLocality("")}
                  className="absolute text-lg text-gray-500 transform -translate-y-1/2 right-3 top-1/2 hover:text-gray-900"
                >
                  <IoMdClose />
                </button>
              )}
            </div> */}

            </div>

            {/* Right Side Fields */}
            <div>
              <div className="flex gap-4">
                {/* Min Price Dropdown */}
                <select
                  value={minPrice}
                  onChange={handleMinChange}
                  className="px-4 py-2 border rounded-lg outline-none w-28"
                >
                  <option value="">₹ Min</option>
                  {priceOptions.map((option, index) => (
                    <option key={index} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>

                {/* Max Price Dropdown */}
                <select
                  value={maxPrice}
                  onChange={handleMaxChange}
                  className="px-4 py-2 border rounded-lg outline-none w-28"
                >
                  <option value="">₹ Max</option>
                  {priceOptions.map((option, index) => (
                    <option key={index} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>

              {/* Error Message */}
              {priceError && (
                <p className="mt-1 text-sm text-center text-red-500">{priceError}</p>
              )}
            </div>

          </div>

          <div className="grid grid-cols-1 gap-4 mt-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-3">
            {Array.isArray(projects) && projects.length > 0 ? (
              projects.map((project) => (
                <ProjectCard
                  key={project._id}
                  project={project}
                  onDelete={handleDelete}
                />
              ))
            ) : (
              <p className="text-center text-gray-500">No projects found</p>
            )}
          </div>

          {currentPage < totalPages && (
            <div ref={loadMoreRef} className="h-10"></div>
          )}

          {isFetching && (
            <div className="mt-4 text-center">
              <div className="alert alert-secondary">Loading more projects...</div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default Projects;
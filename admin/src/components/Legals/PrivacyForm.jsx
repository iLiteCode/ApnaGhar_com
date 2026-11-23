import React, { useState, useEffect } from 'react';
import { EditorState, ContentState, convertFromHTML } from 'draft-js';
import TextEditor from './TextEditor';
import { stateToHTML } from 'draft-js-export-html';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faLock } from '@fortawesome/free-solid-svg-icons'; 

const PrivacyForm = () => {
    const [editorState, setEditorState] = useState(EditorState.createEmpty());
    const [privacyId, setPrivacyId] = useState('');
    const [error, setError] = useState(null);
    const [successMessage, setSuccessMessage] = useState(null);

    // Fetch the existing Privacy Policy content
    const fetchContent = () => {
        fetch(`${process.env.REACT_APP_API_BASE_URL}/cust_api/get-privacy-policy`)
       
            .then((response) => response.json())
            .then((data) => {
                if (data.status === 1 && data.data.length > 0) {
                    const privacyData = data.data[0];
                    setPrivacyId(privacyData._id);

                    // Check if the content is HTML and set the editor content
                    if (privacyData.content) {
                        const blocksFromHTML = convertFromHTML(privacyData.content);
                        const contentState = ContentState.createFromBlockArray(
                            blocksFromHTML.contentBlocks,
                            blocksFromHTML.entityMap
                        );
                        setEditorState(EditorState.createWithContent(contentState));
                    }
                }
            })
            .catch((error) => {
                console.error('Error fetching Privacy Policy content:', error);
                setError('Failed to fetch Privacy Policy content.');
            });
    };

    useEffect(() => {
        fetchContent();
    }, []);

    // Handle form submission
    const handleSubmit = (e) => {
        e.preventDefault();

        const contentState = editorState.getCurrentContent();
        const htmlContent = stateToHTML(contentState); // Convert contentState to HTML
        setSuccessMessage('');
        setError('');

        // Prepare payload for API
        const payload = {
            content: htmlContent, // Store as HTML
            privacy_id: privacyId
        };

        // POST request to save the updated Privacy Policy content
        fetch(`${process.env.REACT_APP_API_BASE_URL}/api/add_privacy`, {
            
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(payload),
        })
            .then((response) => response.json())
            .then((data) => {
                if (data.status === 1) {
                    setSuccessMessage('Privacy Policy updated successfully');
                    fetchContent(); // Refetch the updated content
                } else {
                    setError('Failed to update Privacy Policy.');
                }
            })
            .catch((error) => {
                console.error('Error updating Privacy Policy:', error);
                setError('Failed to update Privacy Policy.');
            });
    };

    return (
        <div className="w-100 container-fluid mt-28">
            {error && <div className="alert alert-danger">{error}</div>}
            {successMessage && <div className="alert alert-success">{successMessage}</div>}

            <form onSubmit={handleSubmit} className="p-2 bg-white border rounded shadow-lg">
                <div className="row">
                <div className="col-md-12">
                        <h4 className="p-2 m-2 text-center bg-white border rounded shadow-sm">
                            <FontAwesomeIcon icon={faLock} className="mr-2 text-black" />
                            Privacy Policy
                        </h4>
                    </div>

                    <div className="col-md-12">
                        <TextEditor
                            editorState={editorState}
                            onEditorStateChange={setEditorState}
                        />
                    </div>
                </div>
                <div className="text-center col-md-12">
                    <button type="submit" className="mt-4 btn btn-primary">
                        Save
                    </button>
                </div>
            </form>
        </div>
    );
};

export default PrivacyForm;

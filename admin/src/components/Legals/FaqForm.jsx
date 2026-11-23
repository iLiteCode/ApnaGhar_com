import React, { useState, useEffect } from 'react';
import { EditorState, ContentState, convertFromHTML } from 'draft-js';
import TextEditor from './TextEditor';
import { stateToHTML } from 'draft-js-export-html';
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome';
import { faQuestionCircle } from '@fortawesome/free-solid-svg-icons';

const FaqForm = () => {
    const [editorState, setEditorState] = useState(EditorState.createEmpty());
    const [faqId, setFaqId] = useState('');
    const [error, setError] = useState(null);
    const [successMessage, setSuccessMessage] = useState(null);

    // Fetch the existing FAQ content
    const fetchFaqContent = () => {
        fetch(`${process.env.REACT_APP_API_BASE_URL}/cust_api/get-faqs`)
       
            .then((response) => response.json())
            .then((data) => {
                if (data.status === 1 && data.data.length > 0) {
                    const faqData = data.data[0];
                    setFaqId(faqData._id);

                    // Check if the content is HTML and set the editor content
                    if (faqData.content) {
                        const blocksFromHTML = convertFromHTML(faqData.content);
                        const contentState = ContentState.createFromBlockArray(
                            blocksFromHTML.contentBlocks,
                            blocksFromHTML.entityMap
                        );
                        setEditorState(EditorState.createWithContent(contentState));
                    }
                }
            })
            .catch((error) => {
                console.error('Error fetching FAQ content:', error);
                setError('Failed to fetch FAQ content.');
            });
    };

    useEffect(() => {
        fetchFaqContent();
    }, []);

    // Handle form submission
    const handleSubmit = (e) => {
        e.preventDefault();

        const contentState = editorState.getCurrentContent();
        const htmlContent = stateToHTML(contentState); // Convert contentState to HTML

        // Prepare payload for API
        const payload = {
            content: htmlContent, // Store as HTML
            faq_id: faqId
        };

        // POST request to save the updated FAQ content
        fetch(`${process.env.REACT_APP_API_BASE_URL}/api/add_faq`, {
            
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(payload),
        })
            .then((response) => response.json())
            .then((data) => {
                if (data.status === 1) {
                    setSuccessMessage('FAQ updated successfully');
                    fetchFaqContent(); // Refetch the updated content
                } else {
                    setError('Failed to update FAQ.');
                }
            })
            .catch((error) => {
                console.error('Error updating FAQ:', error);
                setError('Failed to update FAQ.');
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
                            <FontAwesomeIcon icon={faQuestionCircle} className="mr-2 text-black" />
                            FAQ's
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

export default FaqForm;

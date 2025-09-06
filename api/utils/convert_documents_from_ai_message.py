def convert_documents_from_ai_message(message):
    metadata = message['metadata']
    files = metadata['files']
    result_files = []
    if files is not None:
        result_files = list(
            map(
                lambda x: {"fileLink": x['filename'], "page": x['page'], "title": x['filename'].split('/')[-1]},
                files
            )
        )

    result_links = []
    links = metadata['link']
    if links is not None:
        result_links = list(
            map(
                lambda x: {"title": x, "link": x},
                links
            )
        )

    return result_files + result_links

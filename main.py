import os
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
from googleapiclient.errors import HttpError
from pathlib import Path
from dotenv import load_dotenv
from typing import List, Dict
import mimetypes


# Path to the service account key file
cur_folder_path = Path(__file__).resolve().parent
SERVICE_ACCOUNT_FILE = cur_folder_path.joinpath('./credentials.json')

# Define the scope
SCOPES = ['https://www.googleapis.com/auth/drive']

# Authenticate and build the service
credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE, scopes=SCOPES)
service = build('drive', 'v3', credentials=credentials)


def create_folder_in_parent(folder_name: str, parent_folder_id: str = None):
    """Create a folder and prints the folder ID
    Returns : Folder Id
    """
    try:
        file_metadata = {
            "name": folder_name,
            "mimeType": "application/vnd.google-apps.folder",
        }

        if parent_folder_id:
            file_metadata["parents"] = [parent_folder_id]

        # pylint: disable=maybe-no-member
        folder = service.files().create(body=file_metadata,
                                        fields="id",
                                        supportsAllDrives=True).execute()
        return folder.get("id")

    except HttpError as error:
        print(f"An error occurred: {error}")
        return None


def upload_a_file(file_path, folder_id):
    # Function to upload a file to Google Drive
    file_name = os.path.basename(file_path)
    try:
        file_metadata = {'name': file_name,
                         "parents": [folder_id]
                         }
        mime_type = mimetypes.guess_type(file_path)[0]
        media = MediaFileUpload(
            file_path, mimetype=mime_type, resumable=True)
        file = service.files().create(body=file_metadata,
                                      media_body=media,
                                      fields='id', supportsAllDrives=True).execute()
        return file.get('id')
    except HttpError as error:
        print(f'An error occurred: {error}')
        return None


def sync_folder_recursive(local_folder, drive_folder_id):
    # Function to sync a local folder with a Google Drive folder
    for root, _, files in os.walk(local_folder):
        for file_name in files:
            file_path = os.path.join(root, file_name)
            print(f'Syncing file: {file_path}')
            upload_a_file(file_path, drive_folder_id)


def list_folder_content(folder_id: str) -> List[Dict]:
    results = service.files().list(
        q=f"'{folder_id}' in parents",
        fields="files(id, name, mimeType)"
    ).execute()
    return results['files']


def clear_folder(folder_id: str):
    files = list_folder_content(folder_id)
    for file in files:
        file_id = file.get('id')
        service.files().delete(fileId=file_id).execute()


def delete_folder_or_file(parent_folder_id: str, folder_file_name: str):
    files = list_folder_content(parent_folder_id)
    for file in files:
        if file.get('name') == folder_file_name:
            file_id = file.get('id')
            service.files().delete(fileId=file_id).execute()


def sync_folder(source_folder_path, drive_folder_id, clear_sub_folder=True, clear_drive_folder=False):
    """
    Clear content in the target drive folder. Upload all content in the local source folder.
    """
    folder_id_map = {}

    # Clear all content in the folder
    if clear_drive_folder:
        clear_folder(drive_folder_id)

    folder_id_map[Path(source_folder_path).absolute(
    ).as_posix()] = drive_folder_id
    print('FOLDER MAP', folder_id_map)

    # List all subfolders recursively in parent folder
    rootdir = Path(source_folder_path)
    folder_list = [f for f in rootdir.glob('**/*') if f.is_dir()]

    # Create sub-folders and record their folder ids
    for folder in folder_list:
        folder_name = folder.name
        parent_id = folder_id_map.get(
            folder.parent.absolute().as_posix())

        if clear_sub_folder:
            delete_folder_or_file(parent_id, folder_name)

        print(folder_name, parent_id)
        folder_id = create_folder_in_parent(folder_name, parent_id)
        folder_id_map[folder.absolute().as_posix()] = folder_id
        print("Create subfolder:", folder_id, parent_id,
              folder.absolute().as_posix())

    # For absolute paths instead of relative the current dir
    file_list = [f for f in rootdir.resolve().glob(
        '**/*') if f.is_file() and (not f.name.startswith("."))]
    for file in file_list:
        parent_id = folder_id_map.get(
            file.parent.absolute().as_posix())
        file_id = upload_a_file(file.absolute().as_posix(), parent_id)
        print("Upload File:", file_id, parent_id,
              file.absolute().as_posix())


if __name__ == '__main__':
    source_targets = []

    load_dotenv()
    NAMES = os.getenv('NAMES', '')
    SOURCE_FOLDER_PATHS = os.getenv('SOURCE_FOLDER_PATHS', '')
    TARGET_FOLDER_IDS = os.getenv('TARGET_FOLDER_IDS', '')

    if (not SOURCE_FOLDER_PATHS) or (not TARGET_FOLDER_IDS):
        print('Source folder path and/or target folder ID not defined. Define them in .env file.')
        exit()

    source_targets = list(
        zip(NAMES.split(','), SOURCE_FOLDER_PATHS.split(','), TARGET_FOLDER_IDS.split(',')))

    for NAME, SOURCE_FOLDER_PATH, DRIVE_FOLDER_ID in source_targets:
        print(NAME, SOURCE_FOLDER_PATH, DRIVE_FOLDER_ID)
        sync_folder(SOURCE_FOLDER_PATH, DRIVE_FOLDER_ID)

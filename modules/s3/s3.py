#  Autor by Lander (c) 2020. Created for Standart-N LLT
import datetime
import json
from firebirdsql import Db
from system import System
import boto3
from botocore.exceptions import ClientError
import os
from ftp import FTP_work



class S3(System):
    def __init__(self, profile_id=None):
        self.logger = self.Logs(__name__)
        self.DB = Db()
        self.profile_id = profile_id
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        self.existPath(self.path)
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')




    def get_Data(self):
        if datetime.datetime.now().strftime('%d') == '1':
            self.expfile.append('products')

        self.logger.info(self.expfile)
        for i in self.expfile:
            self.logger.info(i)
            task=i

            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            val = {}
            lst =[]
            data = self.DB.get_from_base(__name__, task, val)
            for stroka in data:
                stores_dict=zip(self.keys,stroka)
                lst.append(dict(stores_dict))
            result = {"list":lst}
            filename=f'{self.path}{task}.json'
            with open(filename, "w", encoding='utf8') as final:
             json.dump(result,final, ensure_ascii=False, indent=4)
            self.UploadFile(filename)
        self.profile_lst = self.profile_id.split(',')
        for i in self.profile_lst:
            self.logger.info(i)
            task = 'warebase'
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            val = {"profile_id":i}
            lst =[]
            data = self.DB.get_from_base(__name__, task, val)
            for stroka in data:
                stores_dict=zip(self.keys,stroka)
                lst.append(dict(stores_dict))
            result = {"list":lst}
            filename=f'{self.path}{i}.json'
            with open(filename, "w", encoding='utf8') as final:
             json.dump(result,final, ensure_ascii=False, indent=4)
            self.UploadFile(filename)

    def UploadFile(self,file_name):

        FTP_work(self.conf).upload_FTP(file_name, isbynary=True,rename=False)
        aws_access_key_id =  self.read_ini(self.conf, 'PATH_EXPAWS_ACCESS_KEY_ID',self.path_ini)
        aws_secret_access_key = self.read_ini(self.conf, 'AWS_SECRET_ACCESS_KEY',self.path_ini)
        self.boto_upload_file(file_name,'dev-4med-megafarm',access_key=aws_access_key_id,secret_key=aws_secret_access_key)

    def boto_upload_file(self,file_name, bucket, object_name=None, access_key=None, secret_key=None):
        """Upload a file to an S3 bucket

        :param file_name: File to upload
        :param bucket: Bucket to upload to
        :param object_name: S3 object name. If not specified then file_name is used
        :return: True if file was uploaded, else False
        """

        # If S3 object_name was not specified, use file_name
        if object_name is None:
            object_name = os.path.basename(file_name)
        # Create an S3 client with the provided credentials or use default credentials
        if access_key and secret_key:
            s3 = boto3.client('s3', aws_access_key_id=access_key, aws_secret_access_key=secret_key)
        else:
            s3 = boto3.client('s3')

        try:
            # Upload the file
            s3.upload_file(file_name, bucket, object_name)
            print("File uploaded successfully.")
            return True
        except Exception as e:
            print(f"Error uploading file: {e}")
            return False












